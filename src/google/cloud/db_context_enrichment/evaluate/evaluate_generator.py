import importlib
import json
import logging
import os
import re
import sys
import textwrap
import threading
from typing import Any

import yaml

from google.cloud.db_context_enrichment.common import config

from .db_generators.alloydb import AlloyDBConfigGenerator
from .db_generators.base import BaseDBConfigGenerator
from .db_generators.bigquery import BigQueryConfigGenerator
from .db_generators.bigtable import BigtableConfigGenerator
from .db_generators.custom import CustomDBConfigGenerator
from .db_generators.firestore import FirestoreConfigGenerator
from .db_generators.mysql import MySQLConfigGenerator
from .db_generators.postgres import PostgresConfigGenerator
from .db_generators.spanner import SpannerConfigGenerator

logger = logging.getLogger(__name__)

# Constants for EvalBench configuration filenames
DB_CONFIG_NAME = "db_config.yaml"
MODEL_CONFIG_NAME = "model_config.yaml"
RUN_CONFIG_NAME = "run_config.yaml"
LLMRATER_CONFIG_NAME = "llmrater_config.yaml"
GOLDEN_QUERIES_NAME = "golden_queries.json"


def generate_evalbench_configs(
    output_dir: str,
    dataset_path: str,
    context_set_id: str,
    toolbox_config_path: str,
    toolbox_source_name: str,
    execs_per_minute: int | None = None,
    sqlgen_runners: int | None = None,
) -> None:
    """
    Main entrypoint: Generates Evalbench-compatible YAML configurations natively using
    private DB format converters and the google-cloud-geminidataanalytics API validations.

    All output files land under `<output_dir>/eval_configs/`. The generated
    `run_config.yaml` also points evalbench at `<output_dir>/eval_reports/`
    for its results.

    Optional `execs_per_minute` and `sqlgen_runners` overrides replace the
    engine's built-in defaults (`DEFAULT_EXECS_PER_MINUTE` / `DEFAULT_SQLGEN_RUNNERS`).
    """
    if execs_per_minute is not None:
        _validate_positive_int("execs_per_minute", execs_per_minute)
    if sqlgen_runners is not None:
        _validate_positive_int("sqlgen_runners", sqlgen_runners)

    state_md_path = _find_experiment_state_md(output_dir)
    params = _extract_toolbox_params(
        toolbox_config_path, toolbox_source_name, state_md_path
    )
    generator = _get_db_generator(params)

    effective_sqlgen_runners = (
        generator.DEFAULT_SQLGEN_RUNNERS if sqlgen_runners is None else sqlgen_runners
    )

    db_config_yaml = generator.generate_db_config()
    model_config_yaml = _apply_model_execs_per_minute(
        generator.generate_model_config(context_set_id),
        generator.DEFAULT_EXECS_PER_MINUTE,
        execs_per_minute,
    )
    llmrater_config_yaml = _generate_llmrater_config(params.get("project"))
    run_config_yaml = _generate_run_config(
        output_dir, generator.DIALECT, sqlgen_runners=effective_sqlgen_runners
    )

    # Convert simplified dataset to EvalBench standard format
    golden_queries_json = _convert_dataset(dataset_path, generator.DIALECT)

    # Write all files directly
    eval_configs_dir = os.path.join(output_dir, "eval_configs")
    os.makedirs(eval_configs_dir, exist_ok=True)

    with open(os.path.join(eval_configs_dir, DB_CONFIG_NAME), "w") as f:
        f.write(db_config_yaml)

    with open(os.path.join(eval_configs_dir, MODEL_CONFIG_NAME), "w") as f:
        f.write(model_config_yaml)

    with open(os.path.join(eval_configs_dir, RUN_CONFIG_NAME), "w") as f:
        f.write(run_config_yaml)

    with open(os.path.join(eval_configs_dir, LLMRATER_CONFIG_NAME), "w") as f:
        f.write(llmrater_config_yaml)

    with open(os.path.join(eval_configs_dir, GOLDEN_QUERIES_NAME), "w") as f:
        f.write(golden_queries_json)


def _extract_toolbox_params(
    toolbox_config_path: str,
    toolbox_source_name: str,
    state_md_path: str | None = None,
) -> dict[str, Any]:
    """Deterministically extracts connection parameters for a specific database source from tools.yaml.

    For Spanner sources, `state_md_path` (the experiment's `experiment_state.md`) is read for
    the `**Graph Ids**` bullet; for BigQuery, Bigtable, Firestore, Spanner, Cloud SQL, and
    AlloyDB sources it is read for the `**Table Ids**` bullet. If it is None or missing, no
    graph_ids / tables are set.
    """
    try:
        with open(toolbox_config_path) as f:
            content = f.read()
            interpolated = _interpolate_env_vars(content)
            docs = [doc for doc in yaml.safe_load_all(interpolated) if doc]

            source_doc = None
            for doc in docs:
                if (
                    doc.get("kind") == "source"
                    and doc.get("name") == toolbox_source_name
                ):
                    if not doc.get("type"):
                        raise ValueError(
                            f"Selected source '{toolbox_source_name}' is missing the 'type' field."
                        )
                    source_doc = doc
                    break

            if not source_doc:
                raise ValueError(
                    f"Could not find a 'kind: source' named '{toolbox_source_name}' in {toolbox_config_path}"
                )

            # For Spanner sources, the experiment's experiment_state.md is the authoritative single
            # source of truth for graph_ids (QueryData API requires explicit graph_ids in
            # model_config.yaml, whereas tools.yaml only configures MCP Toolbox runtime
            # tools and parameters).
            src_type = (source_doc.get("type") or "").lower()
            if src_type == "spanner" and state_md_path:
                if graph_ids := _parse_graph_ids_from_state_md(state_md_path):
                    source_doc["graph_ids"] = graph_ids

            # Likewise for BigQuery (required) and Spanner / Cloud SQL / AlloyDB / Bigtable /
            # Firestore (optional scoping), table / collection references have no place in a
            # toolbox source block; they come from experiment_state.md (`**Table Ids**` under
            # `## Active Database`).
            if (
                src_type
                in (
                    "bigquery",
                    "bigtable",
                    "firestore",
                    "spanner",
                    "spanner-postgres",
                    "spanner-pg",
                    "cloud-sql-postgres",
                    "cloud-sql-mysql",
                    "alloydb-postgres",
                )
                and state_md_path
            ):
                if table_ids := _parse_table_ids_from_state_md(state_md_path):
                    source_doc["tables"] = table_ids

            return source_doc

    except FileNotFoundError:
        raise ValueError(f"Config file not found: {toolbox_config_path}")
    except PermissionError:
        raise ValueError(
            f"Permission denied reading config file: {toolbox_config_path}"
        )
    except yaml.YAMLError as e:
        raise ValueError(f"Failed to parse {toolbox_config_path} as YAML: {e}")


# How many parent directories above `output_dir` to search for the experiment's
# experiment_state.md. Eval output always lives inside the experiment's hill-climb
# directory (`.context-engineering/experiments/<name>/hillclimb/`, which also holds
# experiment_state.md): iterations write to `<hillclimb>/vN/eval/` (2 levels down)
# and the holdout pass to `<hillclimb>/holdout_eval/` (1 level down). One extra
# level is allowed as slack.
_STATE_MD_MAX_PARENT_LEVELS = 3

_EXPERIMENT_STATE_FILENAME = "experiment_state.md"


def _find_experiment_state_md(output_dir: str) -> str | None:
    """Locates the experiment `experiment_state.md` by walking up from `output_dir`.

    `tools.yaml` and `workspace_state.md` are shared at `.context-engineering/`
    while `experiment_state.md` is per-experiment at
    `.context-engineering/experiments/<name>/hillclimb/experiment_state.md`, so the two are
    not co-located; `output_dir` is the only input that is guaranteed to sit
    inside the experiment workspace. Returns the first `experiment_state.md`
    found in `output_dir` or up to `_STATE_MD_MAX_PARENT_LEVELS` of its parents,
    else None.
    """
    current = os.path.abspath(output_dir)
    for _ in range(_STATE_MD_MAX_PARENT_LEVELS + 1):
        candidate = os.path.join(current, _EXPERIMENT_STATE_FILENAME)
        if os.path.isfile(candidate):
            return candidate
        parent = os.path.dirname(current)
        if parent == current:
            break
        current = parent
    return None


def _parse_graph_ids_from_state_md(state_md_path: str) -> list[str] | None:
    """Parses graph_ids from experiment_state.md.

    experiment_state.md is the authoritative source of truth for the database and graph scope
    because QueryData API requires explicit graph_ids in model_config.yaml to evaluate
    property graphs, whereas tools.yaml only configures MCP Toolbox runtime tools.
    """
    return _parse_list_field_from_state_md(
        state_md_path, r"Graph\s+Ids?", field_name="Graph Ids"
    )


_EMPTY_PLACEHOLDER_RE = re.compile(
    r"^(?:(?:none|n/a|null|nil|all\s+(?:tables|collections))|\(\s*(?:none|n/a|null|nil|all\s+(?:tables|collections))(?:\b.*)?\))$",
    re.IGNORECASE,
)
_VALID_ID_TOKEN_RE = re.compile(r'^[\w.$#"`:/-]+$', re.UNICODE)
_VALID_QUOTED_ID_TOKEN_RE = re.compile(r'^[\w .$#"`:/-]+$', re.UNICODE)


def _is_empty_placeholder(val: str) -> bool:
    s = val.strip()
    return s in ("", "-", "[]", "()") or bool(_EMPTY_PLACEHOLDER_RE.match(s))


def _extract_active_db_section(content: str) -> tuple[str, bool]:
    """Returns `(section_text, found_active_db_heading)`."""
    sec_match = re.search(
        r"^##\s+Active\s+Database\b[^\n]*\n(.*?)(?=^##\s+|\Z)",
        content,
        re.MULTILINE | re.DOTALL | re.IGNORECASE,
    )
    if sec_match:
        return sec_match.group(1), True
    return content, False


def _strip_outer_quotes(token: str) -> tuple[str, bool]:
    s = token.strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in ("'", '"', "`"):
        quote = s[0]
        # Only unwrap when the outer quote spans the whole token rather than
        # closing early (e.g. `"sales"."orders"` or `` `sch`.`Orders` ``).
        if quote not in s[1:-1]:
            return s[1:-1].strip(), True
    return s, False


def _validate_list_items(
    items: list[tuple[str, bool]],
    raw_val: str,
    field_name: str,
    raw_items: list[str] | None = None,
) -> list[str]:
    validated: list[str] = []
    for idx, (item, was_quoted) in enumerate(items):
        rx = _VALID_QUOTED_ID_TOKEN_RE if was_quoted else _VALID_ID_TOKEN_RE
        if not rx.match(item):
            display_raw = raw_items[idx] if raw_items is not None else raw_val
            raise ValueError(
                f"Malformed `{field_name}` value in experiment_state.md: "
                f"{display_raw!r} (invalid identifier {item!r}). Expected a comma-separated "
                "or bracketed list of table/graph IDs, or `(none)`."
            )
        validated.append(item)
    return validated


def _parse_table_ids_from_state_md(state_md_path: str) -> list[str] | None:
    """Parses table or collection IDs from `Table Ids` in experiment_state.md."""
    return _parse_list_field_from_state_md(
        state_md_path, r"Table\s+Ids?", field_name="Table Ids"
    )


def _parse_list_field_from_state_md(
    state_md_path: str, label_pattern: str, field_name: str | None = None
) -> list[str] | None:
    """Parses a `- **<Label>**: [a, b]` (or sub-bulleted) list field from experiment_state.md."""
    display_name = field_name or label_pattern
    if not os.path.exists(state_md_path):
        return None
    with open(state_md_path, encoding="utf-8") as f:
        content = f.read()

    # When `## Active Database` exists, search strictly within it so stale
    # notes elsewhere in the file cannot hijack the active scope.
    section, _has_active_section = _extract_active_db_section(content)
    pattern = rf"(?:^[ \t]*[-*][ \t]*)?\*\*{label_pattern}:?\*\*:?[ \t]*([^\n]*)"
    match = re.search(pattern, section, re.MULTILINE | re.IGNORECASE)
    search_buf = section
    if not match:
        return None

    raw_line = match.group(1)
    # Strip trailing inline comments preceded by whitespace (` # comment`) without
    # truncating valid identifiers containing `#`.
    val_str = re.split(r"\s+#", raw_line, maxsplit=1)[0].strip()

    # If empty on the same line, check for multiline sub-bullets
    if not val_str:
        after_match = search_buf[match.end() :]
        bullet_items = []
        raw_bullets = []
        for line in after_match.splitlines():
            line_stripped = line.strip()
            if not line_stripped:
                continue
            if line_stripped.startswith(("-", "*")) and not re.match(
                r"^[-*]\s*\*\*", line_stripped
            ):
                raw_item = re.split(r"\s+#", line_stripped.lstrip("-* "), maxsplit=1)[
                    0
                ].strip()
                item, was_quoted = _strip_outer_quotes(raw_item)
                if item and not _is_empty_placeholder(item):
                    bullet_items.append((item, was_quoted))
                    raw_bullets.append(raw_item)
            elif (
                line_stripped.startswith("#")
                or line_stripped.startswith("- **")
                or line_stripped.startswith("* **")
            ):
                break
            else:
                break
        if not bullet_items:
            return None
        return _validate_list_items(
            bullet_items, raw_line, display_name, raw_items=raw_bullets
        )

    # Handle explicit empty / none / parenthesized placeholder indicators
    if _is_empty_placeholder(val_str):
        return None

    inner = val_str
    if inner.startswith("[") and inner.endswith("]"):
        inner = inner[1:-1]
    elif inner.startswith("[") or inner.endswith("]"):
        raise ValueError(
            f"Malformed `{display_name}` value in experiment_state.md: {val_str!r}. "
            "Use a plain bracketed list `[table_a, table_b]` with no trailing prose."
        )

    items: list[tuple[str, bool]] = []
    for part in inner.split(","):
        cleaned, was_quoted = _strip_outer_quotes(part)
        if cleaned and not _is_empty_placeholder(cleaned):
            items.append((cleaned, was_quoted))
    if not items:
        return None
    return _validate_list_items(items, val_str, display_name)


def _interpolate_env_vars(raw_yaml: str) -> str:
    """Replaces ${ENV_NAME} or ${ENV_NAME:default_value} with environment variables."""
    # Matches ${VAR_NAME} or ${VAR_NAME:fallback}
    pattern = re.compile(r"\$\{(\w+)(?::([^}]*))?\}")

    def replacer(match):
        var_name = match.group(1)
        fallback = match.group(2)

        if var_name in os.environ:
            return os.environ[var_name]
        if fallback is not None:
            return fallback
        raise ValueError(
            f"Environment variable '{var_name}' not found and no default provided."
        )

    return pattern.sub(replacer, raw_yaml)


_SYS_PATH_LOCK = threading.Lock()


def _import_with_cwd_fallback(mod_name: str):
    """Imports mod_name, falling back to appending os.getcwd() to sys.path."""
    try:
        return importlib.import_module(mod_name)
    except ModuleNotFoundError as e:
        if e.name is None or not (
            mod_name == e.name or mod_name.startswith(e.name + ".")
        ):
            raise
        cwd = os.path.abspath(os.getcwd())
        with _SYS_PATH_LOCK:
            if not any(os.path.abspath(p or cwd) == cwd for p in sys.path):
                # Keep cwd at the end of sys.path so lazy runtime imports work
                # without shadowing standard library or installed packages.
                sys.path.append(cwd)
                importlib.invalidate_caches()
        return importlib.import_module(mod_name)


def _get_db_generator(params: dict[str, Any]) -> BaseDBConfigGenerator:
    """Factory function to build the correct Evaluation Generator."""
    source_type = params.get("type", "").lower()

    generators = {
        AlloyDBConfigGenerator.SOURCE_TYPE: AlloyDBConfigGenerator,
        BigQueryConfigGenerator.SOURCE_TYPE: BigQueryConfigGenerator,
        BigtableConfigGenerator.SOURCE_TYPE: BigtableConfigGenerator,
        PostgresConfigGenerator.SOURCE_TYPE: PostgresConfigGenerator,
        MySQLConfigGenerator.SOURCE_TYPE: MySQLConfigGenerator,
        SpannerConfigGenerator.SOURCE_TYPE: SpannerConfigGenerator,
        "spanner-postgres": SpannerConfigGenerator,
        "spanner-pg": SpannerConfigGenerator,
        FirestoreConfigGenerator.SOURCE_TYPE: FirestoreConfigGenerator,
        CustomDBConfigGenerator.SOURCE_TYPE: CustomDBConfigGenerator,
    }

    # Dynamically register external custom database configuration generators.
    # AUTOCTX_CUSTOM_GENERATORS holds a dotted Python module import path
    # (e.g., "my_package.custom_generators") that exposes a
    # CUSTOM_GENERATORS: dict[str, type[BaseDBConfigGenerator]] mapping
    # custom tools.yaml source types to BaseDBConfigGenerator subclasses.
    custom_gens = {}
    custom_plugin = os.environ.get("AUTOCTX_CUSTOM_GENERATORS")
    if custom_plugin:
        try:
            mod = _import_with_cwd_fallback(custom_plugin)
            custom_gens = getattr(mod, "CUSTOM_GENERATORS", None)
            if custom_gens is None:
                raise AttributeError(
                    f"Custom generator module '{custom_plugin}' must define 'CUSTOM_GENERATORS' dict."
                )
            if not isinstance(custom_gens, dict):
                raise TypeError(
                    f"CUSTOM_GENERATORS in '{custom_plugin}' must be a dictionary, "
                    f"got {type(custom_gens).__name__}."
                )
            generators.update(custom_gens)
        except Exception as e:
            logger.error(
                "Failed to load custom generators from plugin module '%s': %s",
                custom_plugin,
                e,
            )
            raise RuntimeError(
                f"Failed to load custom generators from plugin module '{custom_plugin}': {e}"
            ) from e

    # If the source type is not handled by an external AUTOCTX_CUSTOM_GENERATORS
    # plugin, allow inline connector_class / generator_class in tools.yaml to
    # route directly to CustomDBConfigGenerator.
    if source_type not in custom_gens and (
        "connector_class" in params or "generator_class" in params
    ):
        if (
            source_type in generators
            and source_type != CustomDBConfigGenerator.SOURCE_TYPE
        ):
            logger.warning(
                "Source type '%s' is being overridden by custom connector_class '%s' / generator_class '%s'.",
                source_type,
                params.get("connector_class"),
                params.get("generator_class"),
            )
        return CustomDBConfigGenerator(params)

    if source_type not in generators:
        supported = ", ".join(generators.keys())
        raise ValueError(
            f"Unsupported evaluating toolbox source type: '{source_type}'. Must be one of: {supported}"
        )

    return generators[source_type](params)


def _validate_positive_int(name: str, value: Any) -> int:
    """Validates that a pacing or concurrency setting is a positive integer."""
    if isinstance(value, bool) or not isinstance(value, int) or value <= 0:
        raise ValueError(f"{name} must be a positive integer, got: {value!r}")
    return value


def _apply_model_execs_per_minute(
    model_config_yaml: str,
    default_execs_per_minute: int,
    override: int | None,
) -> str:
    """Ensures `execs_per_minute` is set on `model_config.yaml`."""
    cfg = yaml.safe_load(model_config_yaml)
    if not isinstance(cfg, dict):
        return model_config_yaml
    if override is not None:
        cfg["execs_per_minute"] = override
    elif cfg.get("execs_per_minute") is None:
        cfg["execs_per_minute"] = default_execs_per_minute
    else:
        _validate_positive_int("execs_per_minute", cfg["execs_per_minute"])
        return model_config_yaml
    return yaml.safe_dump(cfg, sort_keys=False, default_flow_style=False).strip()


def _generate_run_config(
    output_dir: str,
    dialect: str,
    sqlgen_runners: int = BaseDBConfigGenerator.DEFAULT_SQLGEN_RUNNERS,
) -> str:
    """Generates the main EvalBench Run Experiment scaffolding.

    Path values embedded in the YAML are normalized to POSIX separators so
    the generated file is consistent across platforms (avoids mixed
    `C:\\out\\eval_configs/db_config.yaml` on Windows and keeps string
    assertions in tests portable).
    """
    output_dir_posix = output_dir.replace(os.sep, "/")
    configs_dir = f"{output_dir_posix}/eval_configs"
    reports_dir = f"{output_dir_posix}/eval_reports"

    return textwrap.dedent(f"""\
        ############################################################
        ### Dataset / Eval Items
        ############################################################
        dataset_config: {configs_dir}/{GOLDEN_QUERIES_NAME}
        dataset_format: evalbench-standard-format
        database_configs:
         - {configs_dir}/{DB_CONFIG_NAME}
        dialect: {dialect}    # DB connection mapping
        query_types:
         - dql

        ############################################################
        ### Prompt and Generation Modules
        ############################################################
        model_config: {configs_dir}/{MODEL_CONFIG_NAME}
        prompt_generator: 'NOOPGenerator'

        ############################################################
        ### Evaluator Execution / Parallelism Tuning
        ############################################################
        runners:
          eval_runners: 4
          sqlgen_runners: {sqlgen_runners}

        ############################################################
        ### Scorer Related Configs
        ############################################################
        scorers:
          llmrater:
            model_config: {configs_dir}/{LLMRATER_CONFIG_NAME}

        ############################################################
        ### Reporting Related Configs
        ############################################################
        reporting:
          csv:
            output_directory: '{reports_dir}/'
    """).strip()


def _generate_llmrater_config(project_id: str) -> str:
    """Generates a dedicated LLM rater model configuration mimicking standard text models."""
    return textwrap.dedent(f"""\
        generator: gcp_vertex_gemini
        vertex_model: {config.get_model_name()}
        gcp_project_id: {project_id}
        gcp_region: global
        base_prompt: ""
        execs_per_minute: 20
    """).strip()


def _convert_dataset(dataset_path: str, dialect: str) -> str:
    """Reads simplified dataset and converts to EvalBench standard format."""
    try:
        with open(dataset_path) as f:
            data = json.load(f)

        if not isinstance(data, list):
            raise ValueError("Dataset must be a JSON list.")

        required_keys = {"id", "nlq", "database", "golden_sql"}
        for i, entry in enumerate(data):
            if not isinstance(entry, dict):
                raise ValueError(f"Dataset entry at index {i} is not a dictionary.")
            missing = required_keys - set(entry.keys())
            if missing:
                raise ValueError(
                    f"Dataset entry at index {i} is missing required keys: {missing}"
                )

        converted = []
        for entry in data:
            converted_entry = {
                "id": entry.get("id"),
                "nl_prompt": entry.get("nlq"),
                "query_type": "DQL",
                "database": entry.get("database"),
                "dialects": [dialect],
                "golden_sql": {dialect: [entry.get("golden_sql")]},
                "eval_query": {},
                "setup_sql": {},
                "cleanup_sql": {},
                "other": {},
                "tags": [],
            }
            converted.append(converted_entry)

        return json.dumps(converted, indent=2)
    except Exception as e:
        raise ValueError(f"Failed to convert dataset at {dataset_path}: {e}")
