import json
import os
import sys
import textwrap
import types
from unittest.mock import mock_open, patch

import pytest
import yaml

from google.cloud.db_context_enrichment.evaluate.evaluate_generator import (
    _get_db_generator,
    generate_evalbench_configs,
)


@pytest.fixture
def valid_postgres_params():
    return {
        "type": "cloud-sql-postgres",
        "project": "test-project",
        "region": "us-central1",
        "instance": "test-instance",
        "database": "test-db",
        "user": "test-user",
        "password": "test-password",
    }


def test_generate_evalbench_configs_file_not_found(tmp_path):
    missing_file = str(tmp_path / "missing_tools.yaml")
    with pytest.raises(ValueError, match="Config file not found"):
        generate_evalbench_configs("exp", "path", "ctx", missing_file, "any-name")


def test_generate_evalbench_configs_permission_error():
    with patch(
        "builtins.open", side_effect=PermissionError("Mocked Permission Denied")
    ):
        with pytest.raises(ValueError, match="Permission denied reading config file"):
            generate_evalbench_configs(
                "exp", "path", "ctx", "fake_tools.yaml", "any-name"
            )


def test_generate_evalbench_configs_missing_source():
    mock_yaml = """
    kind: source
    name: other-source
    type: postgres
    """
    with patch("builtins.open", mock_open(read_data=mock_yaml)):
        with pytest.raises(
            ValueError, match="Could not find a 'kind: source' named 'test-source'"
        ):
            generate_evalbench_configs(
                "exp", "path", "ctx", "/fake/tools.yaml", "test-source"
            )


def test_generate_evalbench_configs_missing_type():
    mock_yaml = """
    kind: source
    name: test-source
    # missing type
    """
    with patch("builtins.open", mock_open(read_data=mock_yaml)):
        with pytest.raises(ValueError, match="is missing the 'type' field"):
            generate_evalbench_configs(
                "exp", "path", "ctx", "/fake/tools.yaml", "test-source"
            )


def test_generate_evalbench_configs_unsupported_type():
    mock_yaml = """
    kind: source
    name: test-source
    type: unknown-db
    """
    with patch("builtins.open", mock_open(read_data=mock_yaml)):
        with pytest.raises(
            ValueError, match="Unsupported evaluating toolbox source type: 'unknown-db'"
        ):
            generate_evalbench_configs(
                "exp", "path", "ctx", "/fake/tools.yaml", "test-source"
            )


def test_generate_evalbench_configs():
    mock_yaml = textwrap.dedent("""\
        ---
        kind: tool
        name: list_tables
        ---
        kind: source
        name: other-source
        type: cloud-sql-mysql
        project: other-project
        region: us-central1
        instance: other-instance
        database: other-db
        user: other-user
        password: other-password
        ---
        kind: source
        name: test-source
        type: cloud-sql-postgres
        project: test-project
        region: us-central1
        instance: test-instance
        database: test-db
        user: test-user
        password: test-password
    """).strip()

    with patch("builtins.open", mock_open(read_data=mock_yaml)) as m:
        with patch(
            "google.cloud.db_context_enrichment.evaluate.evaluate_generator._convert_dataset",
            return_value='[{"mock": "data"}]',
        ):
            with patch(
                "google.cloud.db_context_enrichment.evaluate.evaluate_generator.os.makedirs"
            ) as mock_makedirs:
                configs = generate_evalbench_configs(
                    output_dir="/test/out",
                    dataset_path="/local/path/data.json",
                    context_set_id="context-123",
                    toolbox_config_path="/fake/tools.yaml",
                    toolbox_source_name="test-source",
                )

    assert configs is None
    # Filesystem operations use native separators (backslash on Windows) —
    # match with os.path.join so assertions are platform-portable.
    eval_configs_dir = os.path.join("/test/out", "eval_configs")
    mock_makedirs.assert_called_once_with(eval_configs_dir, exist_ok=True)

    # Verify all file writes
    m.assert_any_call(os.path.join(eval_configs_dir, "db_config.yaml"), "w")
    m.assert_any_call(os.path.join(eval_configs_dir, "model_config.yaml"), "w")
    m.assert_any_call(os.path.join(eval_configs_dir, "run_config.yaml"), "w")
    m.assert_any_call(os.path.join(eval_configs_dir, "llmrater_config.yaml"), "w")
    m.assert_any_call(os.path.join(eval_configs_dir, "golden_queries.json"), "w")

    expected_db_config = textwrap.dedent("""\
        db_type: postgres
        dialect: postgres
        database_name: test-db
        database_path: test-project:us-central1:test-instance
        max_executions_per_minute: 180
        user_name: test-user
        password: test-password
    """).strip()

    expected_model_config = textwrap.dedent("""\
        generator: query_data_api
        project_id: test-project
        location: us-central1
        use_rest_api: true
        execs_per_minute: 30
        context:
          datasource_references:
            cloud_sql_reference:
              database_reference:
                engine: POSTGRESQL
                project_id: test-project
                region: us-central1
                instance_id: test-instance
                database_id: test-db
              agent_context_reference:
                context_set_id: context-123
    """).strip()

    expected_llmrater_config = textwrap.dedent("""\
        generator: gcp_vertex_gemini
        vertex_model: gemini-3.1-flash-lite
        gcp_project_id: test-project
        gcp_region: global
        base_prompt: ""
        execs_per_minute: 20
    """).strip()

    expected_run_config = textwrap.dedent("""\
        ############################################################
        ### Dataset / Eval Items
        ############################################################
        dataset_config: /test/out/eval_configs/golden_queries.json
        dataset_format: evalbench-standard-format
        database_configs:
         - /test/out/eval_configs/db_config.yaml
        dialect: postgres    # DB connection mapping
        query_types:
         - dql

        ############################################################
        ### Prompt and Generation Modules
        ############################################################
        model_config: /test/out/eval_configs/model_config.yaml
        prompt_generator: 'NOOPGenerator'

        ############################################################
        ### Evaluator Execution / Parallelism Tuning
        ############################################################
        runners:
          eval_runners: 4
          sqlgen_runners: 5

        ############################################################
        ### Scorer Related Configs
        ############################################################
        scorers:
          llmrater:
            model_config: /test/out/eval_configs/llmrater_config.yaml

        ############################################################
        ### Reporting Related Configs
        ############################################################
        reporting:
          csv:
            output_directory: '/test/out/eval_reports/'
    """).strip()

    # Verify content written
    m().write.assert_any_call(expected_db_config)
    m().write.assert_any_call(expected_model_config)
    m().write.assert_any_call(expected_llmrater_config)
    m().write.assert_any_call(expected_run_config)
    m().write.assert_any_call('[{"mock": "data"}]')


def test_generate_evalbench_configs_env_interpolation():
    mock_yaml = textwrap.dedent("""\
        kind: source
        name: test-source
        type: cloud-sql-postgres
        project: ${TEST_PROJECT}
        region: us-central1
        instance: test-instance
        database: test-db
        user: test-user
        password: test-password
    """).strip()

    with patch.dict("os.environ", {"TEST_PROJECT": "env-project"}):
        with patch("builtins.open", mock_open(read_data=mock_yaml)) as m:
            with patch(
                "google.cloud.db_context_enrichment.evaluate.evaluate_generator._convert_dataset",
                return_value='[{"mock": "data"}]',
            ):
                with patch(
                    "google.cloud.db_context_enrichment.evaluate.evaluate_generator.os.makedirs"
                ):
                    configs = generate_evalbench_configs(
                        output_dir="/test/out",
                        dataset_path="/local/path/data.json",
                        context_set_id="context-123",
                        toolbox_config_path="/fake/tools.yaml",
                        toolbox_source_name="test-source",
                    )

    assert configs is None
    # assert the project was interpolated in file write
    calls = [call.args[0] for call in m().write.call_args_list]
    assert any("env-project" in call for call in calls)


def test_generate_evalbench_configs_env_fallback():
    mock_yaml = textwrap.dedent("""\
        kind: source
        name: test-source
        type: cloud-sql-postgres
        project: ${TEST_PROJECT:fallback-project}
        region: us-central1
        instance: test-instance
        database: test-db
        user: test-user
        password: test-password
    """).strip()

    with patch.dict("os.environ", {}):  # Ensure empty
        with patch("builtins.open", mock_open(read_data=mock_yaml)) as m:
            with patch(
                "google.cloud.db_context_enrichment.evaluate.evaluate_generator._convert_dataset",
                return_value='[{"mock": "data"}]',
            ):
                with patch(
                    "google.cloud.db_context_enrichment.evaluate.evaluate_generator.os.makedirs"
                ):
                    configs = generate_evalbench_configs(
                        output_dir="/test/out",
                        dataset_path="/local/path/data.json",
                        context_set_id="context-123",
                        toolbox_config_path="/fake/tools.yaml",
                        toolbox_source_name="test-source",
                    )

    assert configs is None
    # assert the project was fallbacked in file write
    calls = [call.args[0] for call in m().write.call_args_list]
    assert any("fallback-project" in call for call in calls)


def test_generate_evalbench_configs_env_missing():
    mock_yaml = textwrap.dedent("""\
        kind: source
        name: test-source
        type: cloud-sql-postgres
        project: ${MISSING_PROJECT}
        region: us-central1
        instance: test-instance
        database: test-db
        user: test-user
        password: test-password
    """).strip()

    with patch.dict("os.environ", {}):
        with patch("builtins.open", mock_open(read_data=mock_yaml)):
            with pytest.raises(
                ValueError,
                match="Environment variable 'MISSING_PROJECT' not found and no default provided.",
            ):
                generate_evalbench_configs(
                    "exp", "path", "ctx", "/fake/tools.yaml", "test-source"
                )


def test_convert_dataset():
    from google.cloud.db_context_enrichment.evaluate.evaluate_generator import (
        _convert_dataset,
    )

    mock_dataset = textwrap.dedent("""\
        [
          {
            "id": "eval_001",
            "database": "my_db",
            "nlq": "Count users",
            "golden_sql": "SELECT COUNT(*) FROM users"
          }
        ]
    """).strip()

    with patch("builtins.open", mock_open(read_data=mock_dataset)):
        result_json = _convert_dataset("/fake/dataset.json", "postgres")

    data = json.loads(result_json)
    assert len(data) == 1
    assert data[0]["id"] == "eval_001"
    assert data[0]["nl_prompt"] == "Count users"
    assert data[0]["golden_sql"]["postgres"] == ["SELECT COUNT(*) FROM users"]
    assert data[0]["query_type"] == "DQL"


def test_convert_dataset_not_list():
    from google.cloud.db_context_enrichment.evaluate.evaluate_generator import (
        _convert_dataset,
    )

    mock_dataset = '{"not": "a list"}'

    with patch("builtins.open", mock_open(read_data=mock_dataset)):
        with pytest.raises(ValueError, match="Dataset must be a JSON list."):
            _convert_dataset("/fake/dataset.json", "postgres")


def test_convert_dataset_missing_keys():
    from google.cloud.db_context_enrichment.evaluate.evaluate_generator import (
        _convert_dataset,
    )

    mock_dataset = textwrap.dedent("""\
        [
          {
            "id": "eval_001",
            "database": "my_db",
            "nlq": "Count users"
          }
        ]
    """).strip()

    with patch("builtins.open", mock_open(read_data=mock_dataset)):
        with pytest.raises(ValueError, match="is missing required keys"):
            _convert_dataset("/fake/dataset.json", "postgres")


def test_convert_dataset_case_sensitive():
    from google.cloud.db_context_enrichment.evaluate.evaluate_generator import (
        _convert_dataset,
    )

    # Rigid format requires exact keys. Uppercase should fail.
    mock_dataset = textwrap.dedent("""\
        [
          {
            "ID": "eval_001",
            "database": "my_db",
            "nlq": "Count users",
            "golden_sql": "SELECT COUNT(*) FROM users"
          }
        ]
    """).strip()

    with patch("builtins.open", mock_open(read_data=mock_dataset)):
        with pytest.raises(ValueError, match="is missing required keys"):
            _convert_dataset("/fake/dataset.json", "postgres")


def test_parse_graph_ids_from_state_md(tmp_path):
    from google.cloud.db_context_enrichment.evaluate.evaluate_generator import (
        _parse_graph_ids_from_state_md,
    )

    state_file = tmp_path / "experiment_state.md"
    state_file.write_text(
        '# State Tracking\n\n## Active Database\n- **Graph Ids**: ["ResearchGraph", "LogisticsNet"]\n'
    )
    assert _parse_graph_ids_from_state_md(str(state_file)) == [
        "ResearchGraph",
        "LogisticsNet",
    ]

    # Empty list
    state_empty = tmp_path / "state_empty.md"
    state_empty.write_text("- **Graph Ids**: []\n")
    assert _parse_graph_ids_from_state_md(str(state_empty)) is None

    # Empty list with trailing comment (template default)
    state_empty_comment = tmp_path / "state_empty_comment.md"
    state_empty_comment.write_text(
        "- **Graph Ids**: [] # (Populated during schema inspection)\n"
    )
    assert _parse_graph_ids_from_state_md(str(state_empty_comment)) is None

    # List with trailing comment
    state_comment = tmp_path / "state_comment.md"
    state_comment.write_text(
        '- **Graph Ids**: ["ResearchGraph", "LogisticsNet"] # some comment\n'
    )
    assert _parse_graph_ids_from_state_md(str(state_comment)) == [
        "ResearchGraph",
        "LogisticsNet",
    ]

    # Unbracketed comma-separated with trailing comment
    state_unbracketed = tmp_path / "state_unbracketed.md"
    state_unbracketed.write_text(
        "- **Graph Ids**: ResearchGraph, LogisticsNet # some comment\n"
    )
    assert _parse_graph_ids_from_state_md(str(state_unbracketed)) == [
        "ResearchGraph",
        "LogisticsNet",
    ]

    # None / N/A / dash sentinels
    state_none = tmp_path / "state_none.md"
    state_none.write_text("- **Graph Ids**: None\n")
    assert _parse_graph_ids_from_state_md(str(state_none)) is None

    state_na = tmp_path / "state_na.md"
    state_na.write_text("- **Graph Ids**: N/A # none available\n")
    assert _parse_graph_ids_from_state_md(str(state_na)) is None

    state_dash = tmp_path / "state_dash.md"
    state_dash.write_text("- **Graph Ids**: -\n")
    assert _parse_graph_ids_from_state_md(str(state_dash)) is None

    # Colon inside bold
    state_colon_inside = tmp_path / "state_colon_inside.md"
    state_colon_inside.write_text('**Graph Ids:** ["ResearchGraph"]\n')
    assert _parse_graph_ids_from_state_md(str(state_colon_inside)) == ["ResearchGraph"]

    # Multiline bullet items
    state_multiline = tmp_path / "state_multiline.md"
    state_multiline.write_text(
        textwrap.dedent("""\
            # State Tracking
            - **Source Name**: spanner-db
            - **Graph Ids**:
              - ResearchGraph
              - `LogisticsNet`
            - **Other Setting**: something_else
        """)
    )
    assert _parse_graph_ids_from_state_md(str(state_multiline)) == [
        "ResearchGraph",
        "LogisticsNet",
    ]

    # Missing file
    assert _parse_graph_ids_from_state_md(str(tmp_path / "nonexistent.md")) is None


_LAYOUT_SPEC = os.path.join(
    os.path.dirname(__file__),
    *([os.pardir] * 5),
    "plugin",
    "skills",
    "context-engineering-hillclimb",
    "references",
    "layout.md",
)


def _documented_state_md_example() -> str:
    """Returns the example ``experiment_state.md`` block from the layout reference verbatim."""
    with open(_LAYOUT_SPEC, encoding="utf-8") as f:
        doc = f.read()
    start = doc.index("# Hill-Climbing Experiment:")
    end = doc.index("```", start)
    return doc[start:end]


def test_parse_graph_ids_from_documented_state_md_example(tmp_path):
    """Regression guard for the documented experiment_state.md shape.

    The layout reference is what agents copy when writing experiment_state.md, so
    the parser must keep working against it as documented.
    """
    from google.cloud.db_context_enrichment.evaluate.evaluate_generator import (
        _parse_graph_ids_from_state_md,
    )

    example = _documented_state_md_example()
    assert "- **Graph Ids**: []" in example

    state_file = tmp_path / "experiment_state.md"
    state_file.write_text(example)
    assert _parse_graph_ids_from_state_md(str(state_file)) is None

    spanner = example.replace(
        "- **Graph Ids**: []",
        '- **Graph Ids**: ["FinGraph", "SupplyChain"]',
    )
    state_spanner = tmp_path / "state_spanner.md"
    state_spanner.write_text(spanner)
    assert _parse_graph_ids_from_state_md(str(state_spanner)) == [
        "FinGraph",
        "SupplyChain",
    ]


def _write_spanner_workspace(tmp_path, experiment="exp1", graph_ids_line=None):
    """Lays out the real workspace shape:

    .context-engineering/tools.yaml                      (shared)
    .context-engineering/experiments/<exp>/hillclimb/experiment_state.md  (per experiment)
    .context-engineering/experiments/<exp>/dataset.json
    """
    ce_dir = tmp_path / ".context-engineering"
    exp_dir = ce_dir / "experiments" / experiment
    (exp_dir / "hillclimb").mkdir(parents=True)

    tools_yaml = ce_dir / "tools.yaml"
    tools_yaml.write_text(
        textwrap.dedent("""\
            kind: source
            name: spanner-source
            type: spanner
            project: test-project
            instance: test-instance
            database: test-db
        """)
    )

    if graph_ids_line is not None:
        (exp_dir / "hillclimb" / "experiment_state.md").write_text(
            textwrap.dedent(f"""\
                # Hill-Climbing Experiment: {experiment}

                ## Active Database
                - **Source Name**: spanner-source
                - **Type**: spanner
                {graph_ids_line}
            """)
        )

    dataset_json = exp_dir / "dataset.json"
    dataset_json.write_text(
        json.dumps(
            [{"id": "1", "database": "test-db", "nlq": "q", "golden_sql": "SELECT 1"}]
        )
    )
    return tools_yaml, exp_dir, dataset_json


def _spanner_db_reference(out_dir):
    model_config_path = out_dir / "eval_configs" / "model_config.yaml"
    assert model_config_path.exists()
    model_config = yaml.safe_load(model_config_path.read_text())
    assert model_config["use_rest_api"] is True
    return model_config["context"]["datasource_references"]["spanner_reference"][
        "database_reference"
    ]


@pytest.mark.parametrize(
    "output_subdir",
    ["v1/eval", "holdout_eval"],
    ids=["hillclimb-iteration", "holdout"],
)
def test_generate_evalbench_configs_spanner_graph_from_experiment_state_md(
    tmp_path, output_subdir
):
    tools_yaml, exp_dir, dataset_json = _write_spanner_workspace(
        tmp_path, graph_ids_line='- **Graph Ids**: ["ResearchGraph", "LogisticsNet"]'
    )
    out_dir = exp_dir / "hillclimb" / output_subdir

    generate_evalbench_configs(
        output_dir=str(out_dir),
        dataset_path=str(dataset_json),
        context_set_id="projects/test-project/locations/us-central1/contextSets/context-123",
        toolbox_config_path=str(tools_yaml),
        toolbox_source_name="spanner-source",
    )

    assert _spanner_db_reference(out_dir)["graph_ids"] == [
        "ResearchGraph",
        "LogisticsNet",
    ]


def test_generate_evalbench_configs_spanner_no_state_md_graphs(tmp_path):
    tools_yaml, exp_dir, dataset_json = _write_spanner_workspace(
        tmp_path, graph_ids_line="- **Graph Ids**: []"
    )
    out_dir = exp_dir / "hillclimb" / "v1" / "eval"

    generate_evalbench_configs(
        output_dir=str(out_dir),
        dataset_path=str(dataset_json),
        context_set_id="projects/test-project/locations/us-central1/contextSets/context-123",
        toolbox_config_path=str(tools_yaml),
        toolbox_source_name="spanner-source",
    )

    assert "graph_ids" not in _spanner_db_reference(out_dir)


def test_generate_evalbench_configs_spanner_ignores_state_md_next_to_tools_yaml(
    tmp_path,
):
    """A stray experiment_state.md beside the shared tools.yaml must not leak graph ids into
    an experiment that has none of its own."""
    tools_yaml, exp_dir, dataset_json = _write_spanner_workspace(
        tmp_path, graph_ids_line=None
    )
    (tools_yaml.parent / "experiment_state.md").write_text(
        '## Active Database\n- **Graph Ids**: ["StaleGraph"]\n'
    )
    out_dir = exp_dir / "hillclimb" / "v1" / "eval"

    generate_evalbench_configs(
        output_dir=str(out_dir),
        dataset_path=str(dataset_json),
        context_set_id="projects/test-project/locations/us-central1/contextSets/context-123",
        toolbox_config_path=str(tools_yaml),
        toolbox_source_name="spanner-source",
    )

    assert "graph_ids" not in _spanner_db_reference(out_dir)


def test_find_experiment_state_md_walks_up_bounded(tmp_path):
    from google.cloud.db_context_enrichment.evaluate.evaluate_generator import (
        _STATE_MD_MAX_PARENT_LEVELS,
        _find_experiment_state_md,
    )

    root = tmp_path / "exp"
    root.mkdir()
    state_md = root / "experiment_state.md"
    state_md.write_text("# state\n")

    # output_dir itself, and each allowed parent level, resolve to the root experiment_state.md.
    assert _find_experiment_state_md(str(root)) == str(state_md)
    nested = root
    for _ in range(_STATE_MD_MAX_PARENT_LEVELS):
        nested = nested / "d"
    assert _find_experiment_state_md(str(nested)) == str(state_md)

    # One level too deep is out of range.
    assert _find_experiment_state_md(str(nested / "too-deep")) is None

    # No experiment_state.md anywhere above → None (and no crash walking to filesystem root).
    assert _find_experiment_state_md(str(tmp_path / "elsewhere")) is None


def test_find_experiment_state_md_ignores_other_filenames(tmp_path):
    """Only `experiment_state.md` is the experiment record; a `state.md` is not."""
    from google.cloud.db_context_enrichment.evaluate.evaluate_generator import (
        _find_experiment_state_md,
    )

    root = tmp_path / "exp"
    (root / "v1" / "eval").mkdir(parents=True)
    (root / "state.md").write_text("# not the experiment record\n")
    assert _find_experiment_state_md(str(root / "v1" / "eval")) is None

    current = root / "experiment_state.md"
    current.write_text("# current\n")
    assert _find_experiment_state_md(str(root / "v1" / "eval")) == str(current)


def test_generate_evalbench_configs_bigquery_tables_from_state_md(tmp_path):
    """BigQuery `Table Ids` are read from the experiment's `hillclimb/experiment_state.md`,
    located by walking up from `output_dir` — never from a file beside `tools.yaml`."""
    ce_dir = tmp_path / ".context-engineering"
    exp_dir = ce_dir / "experiments" / "bq-exp"
    (exp_dir / "hillclimb").mkdir(parents=True)

    tools_yaml = ce_dir / "tools.yaml"
    tools_yaml.write_text(
        textwrap.dedent("""\
            kind: source
            name: bq-source
            type: bigquery
            project: test-project
            location: US
            allowedDatasets:
              - test_dataset
        """)
    )
    # A stray legacy file beside tools.yaml must be ignored.
    (ce_dir / "state.md").write_text(
        "## Active Database\n- **Table Ids**: [wrong_table]\n"
    )

    (exp_dir / "hillclimb" / "experiment_state.md").write_text(
        textwrap.dedent("""\
            # Hill-Climbing Experiment: bq-exp

            ## Active Database
            - **Source Name**: bq-source
            - **Type**: bigquery
            - **Table Ids**: [orders, customers]
        """)
    )

    dataset_json = exp_dir / "dataset.json"
    dataset_json.write_text(
        json.dumps(
            [
                {
                    "id": "1",
                    "database": "test_dataset",
                    "nlq": "q",
                    "golden_sql": "SELECT 1",
                }
            ]
        )
    )

    out_dir = exp_dir / "hillclimb" / "v0" / "eval"

    generate_evalbench_configs(
        output_dir=str(out_dir),
        dataset_path=str(dataset_json),
        context_set_id="projects/test-project/locations/us-central1/contextSets/context-123",
        toolbox_config_path=str(tools_yaml),
        toolbox_source_name="bq-source",
    )

    db_config = yaml.safe_load(
        (out_dir / "eval_configs" / "db_config.yaml").read_text()
    )
    assert db_config["database_name"] == "test_dataset"
    assert db_config["location"] == "US"

    model_config = yaml.safe_load(
        (out_dir / "eval_configs" / "model_config.yaml").read_text()
    )
    assert model_config["location"] == "global"
    bq_ref = model_config["context"]["datasource_references"]["bq"]
    assert [t["table_id"] for t in bq_ref["table_references"]] == [
        "orders",
        "customers",
    ]
    assert {t["dataset_id"] for t in bq_ref["table_references"]} == {"test_dataset"}


def test_generate_evalbench_configs_bigquery_no_state_md_tables(tmp_path):
    tools_yaml = tmp_path / "tools.yaml"
    tools_yaml.write_text(
        textwrap.dedent("""\
            kind: source
            name: bq-source
            type: bigquery
            project: test-project
            allowedDatasets: [test_dataset]
        """)
    )
    dataset_json = tmp_path / "dataset.json"
    dataset_json.write_text(
        json.dumps(
            [
                {
                    "id": "1",
                    "database": "test_dataset",
                    "nlq": "q",
                    "golden_sql": "SELECT 1",
                }
            ]
        )
    )

    with pytest.raises(ValueError, match="Table Ids"):
        generate_evalbench_configs(
            output_dir=str(tmp_path / "out"),
            dataset_path=str(dataset_json),
            context_set_id="ctx",
            toolbox_config_path=str(tools_yaml),
            toolbox_source_name="bq-source",
        )


def test_generate_evalbench_configs_spanner_postgres():
    tools_yaml_content = textwrap.dedent("""\
        kind: source
        name: spanner-pg-source
        type: spanner
        project: test-project
        instance: test-instance
        database: test-db
        engine: POSTGRESQL
    """).strip()

    with patch("builtins.open", mock_open(read_data=tools_yaml_content)) as m:
        with patch(
            "google.cloud.db_context_enrichment.evaluate.evaluate_generator._convert_dataset",
            return_value='[{"mock": "data"}]',
        ):
            with patch(
                "google.cloud.db_context_enrichment.evaluate.evaluate_generator.os.makedirs"
            ):
                generate_evalbench_configs(
                    output_dir="/test/out",
                    dataset_path="/fake/dataset.json",
                    context_set_id="projects/test-project/locations/us-central1/contextSets/context-123",
                    toolbox_config_path="/fake/tools.yaml",
                    toolbox_source_name="spanner-pg-source",
                )

    written_data = {}
    for call in m().write.call_args_list:
        content = call[0][0]
        if "spanner_reference" in content:
            written_data["model_config"] = content
        elif "db_type: spanner" in content:
            written_data["db_config"] = content
        elif "dialect: spanner_pg" in content and "dataset_config" in content:
            written_data["run_config"] = content

    assert "model_config" in written_data
    model_config = yaml.safe_load(written_data["model_config"])
    spanner_ref = model_config["context"]["datasource_references"]["spanner_reference"]
    assert spanner_ref["database_reference"]["engine"] == "POSTGRESQL"

    assert "db_config" in written_data
    db_config = yaml.safe_load(written_data["db_config"])
    assert db_config["dialect"] == "spanner_pg"
    assert db_config["db_type"] == "spanner"

    assert "run_config" in written_data
    run_config = yaml.safe_load(written_data["run_config"])
    assert run_config["dialect"] == "spanner_pg"


def test_generate_evalbench_configs_bigtable():
    mock_yaml = textwrap.dedent("""\
        ---
        kind: source
        name: test-bigtable-source
        type: bigtable
        project: test-project
        instance: test-instance
    """).strip()

    with patch("builtins.open", mock_open(read_data=mock_yaml)) as m:
        with patch(
            "google.cloud.db_context_enrichment.evaluate.evaluate_generator._convert_dataset",
            return_value='[{"mock": "data"}]',
        ):
            with patch(
                "google.cloud.db_context_enrichment.evaluate.evaluate_generator.os.makedirs"
            ) as mock_makedirs:
                generate_evalbench_configs(
                    output_dir="/test/out",
                    dataset_path="/local/path/data.json",
                    context_set_id="projects/test-project/locations/global/contextSets/test-ctx",
                    toolbox_config_path="/fake/tools.yaml",
                    toolbox_source_name="test-bigtable-source",
                )

    mock_makedirs.assert_called_once_with("/test/out/eval_configs", exist_ok=True)
    calls = [call.args[0] for call in m().write.call_args_list]
    assert any("bigtable" in call for call in calls)
    assert any("bigtable_reference" in call for call in calls)


def test_generate_evalbench_configs_bigtable_tables_from_state_md(tmp_path):
    """Bigtable optional `Table Ids` are read from `experiment_state.md` and passed as `table_ids`."""
    ce_dir = tmp_path / ".context-engineering"
    exp_dir = ce_dir / "experiments" / "bt-exp"
    (exp_dir / "hillclimb").mkdir(parents=True)

    tools_yaml = ce_dir / "tools.yaml"
    tools_yaml.write_text(
        textwrap.dedent("""\
            kind: source
            name: bt-source
            type: bigtable
            project: test-project
            instance: test-instance
        """)
    )
    (exp_dir / "hillclimb" / "experiment_state.md").write_text(
        textwrap.dedent("""\
            # Hill-Climbing Experiment: bt-exp

            ## Active Database
            - **Source Name**: bt-source
            - **Type**: bigtable
            - **Table Ids**: ["hotels", "hotels_view"]
        """)
    )

    dataset_json = exp_dir / "dataset.json"
    dataset_json.write_text(
        json.dumps(
            [
                {
                    "id": "1",
                    "database": "test-instance",
                    "nlq": "q",
                    "golden_sql": "SELECT 1",
                }
            ]
        )
    )

    out_dir = exp_dir / "hillclimb" / "v0" / "eval"
    generate_evalbench_configs(
        output_dir=str(out_dir),
        dataset_path=str(dataset_json),
        context_set_id="projects/test-project/locations/global/contextSets/context-123",
        toolbox_config_path=str(tools_yaml),
        toolbox_source_name="bt-source",
    )

    model_config = yaml.safe_load(
        (out_dir / "eval_configs" / "model_config.yaml").read_text()
    )
    bt_ref = model_config["context"]["datasource_references"]["bigtable_reference"]
    assert bt_ref["database_reference"] == {
        "project_id": "test-project",
        "instance_id": "test-instance",
        "table_ids": ["hotels", "hotels_view"],
    }


def test_generate_evalbench_configs_firestore_tables_from_state_md(tmp_path):
    """Firestore optional `Table Ids` are read from `experiment_state.md` and passed as `collection_ids`."""
    ce_dir = tmp_path / ".context-engineering"
    exp_dir = ce_dir / "experiments" / "fs-exp"
    (exp_dir / "hillclimb").mkdir(parents=True)

    tools_yaml = ce_dir / "tools.yaml"
    tools_yaml.write_text(
        textwrap.dedent("""\
            kind: source
            name: fs-source
            type: firestore
            project: test-project
            database: "my-firestore-db"
        """)
    )
    (exp_dir / "hillclimb" / "experiment_state.md").write_text(
        textwrap.dedent("""\
            # Hill-Climbing Experiment: fs-exp

            ## Active Database
            - **Source Name**: fs-source
            - **Type**: firestore
            - **Table Ids**: ["orders", "customers"]
        """)
    )

    dataset_json = exp_dir / "dataset.json"
    dataset_json.write_text(
        json.dumps(
            [
                {
                    "id": "1",
                    "database": "my-firestore-db",
                    "nlq": "Find completed orders",
                    "golden_sql": "db.orders.find({ status: 'completed' })",
                }
            ]
        )
    )

    out_dir = exp_dir / "hillclimb" / "v0" / "eval"
    generate_evalbench_configs(
        output_dir=str(out_dir),
        dataset_path=str(dataset_json),
        context_set_id="projects/test-project/locations/us-central1/contextSets/context-123",
        toolbox_config_path=str(tools_yaml),
        toolbox_source_name="fs-source",
    )

    db_config = yaml.safe_load(
        (out_dir / "eval_configs" / "db_config.yaml").read_text()
    )
    assert db_config["db_type"] == "mongodb"
    assert db_config["dialect"] == "mongodb"
    assert (
        db_config["firestore_database"]
        == "projects/test-project/databases/my-firestore-db"
    )

    model_config = yaml.safe_load(
        (out_dir / "eval_configs" / "model_config.yaml").read_text()
    )
    fs_ref = model_config["context"]["datasource_references"]["firestore_reference"]
    assert fs_ref["database_reference"] == {
        "project_id": "test-project",
        "database_id": "my-firestore-db",
        "collection_ids": ["orders", "customers"],
    }


def test_generate_evalbench_configs_custom_type():
    tools_yaml_content = textwrap.dedent("""\
        kind: source
        name: custom-engine-source
        type: custom
        connector_class: my_package.connectors.CustomDB
        generator_class: my_package.generators.CustomGenerator
        dialect: custom_sql
        server: /custom/endpoint
        database: test_db
    """).strip()

    with patch("builtins.open", mock_open(read_data=tools_yaml_content)) as m:
        with patch(
            "google.cloud.db_context_enrichment.evaluate.evaluate_generator._convert_dataset",
            return_value='[{"mock": "data"}]',
        ):
            with patch(
                "google.cloud.db_context_enrichment.evaluate.evaluate_generator.os.makedirs"
            ):
                generate_evalbench_configs(
                    output_dir="/test/out",
                    dataset_path="/fake/dataset.json",
                    context_set_id="custom-ctx-id",
                    toolbox_config_path="/fake/tools.yaml",
                    toolbox_source_name="custom-engine-source",
                )

    written_data = {}
    for call in m().write.call_args_list:
        content = call[0][0]
        if "generator: custom" in content:
            written_data["model_config"] = content
        elif "db_type: custom" in content:
            written_data["db_config"] = content
        elif "dialect: custom_sql" in content and "dataset_config" in content:
            written_data["run_config"] = content

    assert "db_config" in written_data
    db_config = yaml.safe_load(written_data["db_config"])
    assert db_config["db_type"] == "custom"
    assert db_config["connector_class"] == "my_package.connectors.CustomDB"
    assert db_config["dialect"] == "custom_sql"
    assert db_config["server"] == "/custom/endpoint"
    assert db_config["database"] == "test_db"

    assert "model_config" in written_data
    model_config = yaml.safe_load(written_data["model_config"])
    assert model_config["generator"] == "custom"
    assert model_config["generator_class"] == "my_package.generators.CustomGenerator"
    assert model_config["context_set_id"] == "custom-ctx-id"
    assert model_config["server"] == "/custom/endpoint"

    assert "run_config" in written_data
    run_config = yaml.safe_load(written_data["run_config"])
    assert run_config["dialect"] == "custom_sql"


def test_generate_evalbench_configs_custom_missing_classes():
    tools_yaml_content = textwrap.dedent("""\
        kind: source
        name: invalid-custom-source
        type: custom
        dialect: custom_sql
    """).strip()

    with patch("builtins.open", mock_open(read_data=tools_yaml_content)):
        with pytest.raises(
            ValueError,
            match="Custom source configuration must specify at least 'connector_class' or 'generator_class'",
        ):
            generate_evalbench_configs(
                output_dir="/test/out",
                dataset_path="/fake/dataset.json",
                context_set_id="custom-ctx-id",
                toolbox_config_path="/fake/tools.yaml",
                toolbox_source_name="invalid-custom-source",
            )


def test_generate_evalbench_configs_inferred_custom_from_connector_class():
    tools_yaml_content = textwrap.dedent("""\
        kind: source
        name: inferred-custom-source
        type: pluggable_engine
        connector_class: pkg.DBConnector
        generator_class: pkg.ModelGen
        dialect: special_sql
    """).strip()

    with patch("builtins.open", mock_open(read_data=tools_yaml_content)) as m:
        with patch(
            "google.cloud.db_context_enrichment.evaluate.evaluate_generator._convert_dataset",
            return_value='[{"mock": "data"}]',
        ):
            with patch(
                "google.cloud.db_context_enrichment.evaluate.evaluate_generator.os.makedirs"
            ):
                generate_evalbench_configs(
                    output_dir="/test/out",
                    dataset_path="/fake/dataset.json",
                    context_set_id="custom-ctx-id",
                    toolbox_config_path="/fake/tools.yaml",
                    toolbox_source_name="inferred-custom-source",
                )

    written_data = {}
    for call in m().write.call_args_list:
        content = call[0][0]
        if "generator: custom" in content:
            written_data["model_config"] = content
        elif "db_type: custom" in content:
            written_data["db_config"] = content

    assert "db_config" in written_data
    db_config = yaml.safe_load(written_data["db_config"])
    assert db_config["connector_class"] == "pkg.DBConnector"
    assert db_config["dialect"] == "special_sql"


def test_get_db_generator_plugin_registration(monkeypatch):
    class MockCustomGenerator:
        SOURCE_TYPE = "snowflake_test"

        def __init__(self, params):
            self.params = params

    mock_mod = types.ModuleType("mock_custom_plugin")
    mock_mod.CUSTOM_GENERATORS = {"snowflake_test": MockCustomGenerator}

    monkeypatch.setenv("AUTOCTX_CUSTOM_GENERATORS", "mock_custom_plugin")
    with patch("importlib.import_module", return_value=mock_mod):
        gen = _get_db_generator({"type": "snowflake_test"})
        assert isinstance(gen, MockCustomGenerator)


def test_get_db_generator_plugin_import_failure(monkeypatch):
    monkeypatch.setenv("AUTOCTX_CUSTOM_GENERATORS", "nonexistent.module.path")
    with pytest.raises(
        RuntimeError, match="Failed to load custom generators from plugin module"
    ):
        _get_db_generator({"type": "custom"})


def test_get_db_generator_plugin_missing_custom_generators_attr(monkeypatch):
    mock_mod = types.ModuleType("empty_plugin")
    monkeypatch.setenv("AUTOCTX_CUSTOM_GENERATORS", "empty_plugin")
    with patch("importlib.import_module", return_value=mock_mod):
        with pytest.raises(RuntimeError, match="must define 'CUSTOM_GENERATORS' dict"):
            _get_db_generator({"type": "custom"})


def test_get_db_generator_plugin_custom_generators_not_a_dict(monkeypatch):
    mock_mod = types.ModuleType("invalid_plugin")
    mock_mod.CUSTOM_GENERATORS = ["not", "a", "dict"]
    monkeypatch.setenv("AUTOCTX_CUSTOM_GENERATORS", "invalid_plugin")
    with patch("importlib.import_module", return_value=mock_mod):
        with pytest.raises(RuntimeError, match="must be a dictionary, got list"):
            _get_db_generator({"type": "custom"})


def test_get_db_generator_known_type_override_warning(caplog):
    import logging

    params = {
        "type": "cloud-sql-postgres",
        "connector_class": "my_pkg.connectors.CustomPostgres",
        "dialect": "postgres",
    }
    with caplog.at_level(logging.WARNING):
        gen = _get_db_generator(params)
        from google.cloud.db_context_enrichment.evaluate.db_generators.custom import (
            CustomDBConfigGenerator,
        )

        assert isinstance(gen, CustomDBConfigGenerator)
        assert (
            "Source type 'cloud-sql-postgres' is being overridden by custom connector_class 'my_pkg.connectors.CustomPostgres'"
            in caplog.text
        )


def test_generate_evalbench_configs_custom_connector_only():
    tools_yaml_content = textwrap.dedent("""\
        kind: source
        name: custom-connector-only
        type: custom
        connector_class: my_package.connectors.CustomDB
        dialect: custom_sql
        server: /custom/endpoint
    """).strip()

    with patch("builtins.open", mock_open(read_data=tools_yaml_content)) as m:
        with patch(
            "google.cloud.db_context_enrichment.evaluate.evaluate_generator._convert_dataset",
            return_value='[{"mock": "data"}]',
        ):
            with patch(
                "google.cloud.db_context_enrichment.evaluate.evaluate_generator.os.makedirs"
            ):
                generate_evalbench_configs(
                    output_dir="/test/out",
                    dataset_path="/fake/dataset.json",
                    context_set_id="custom-ctx-id",
                    toolbox_config_path="/fake/tools.yaml",
                    toolbox_source_name="custom-connector-only",
                )

    written_data = {}
    for call in m().write.call_args_list:
        content = call[0][0]
        if "generator: query_data_api" in content:
            written_data["model_config"] = content
        elif "db_type: custom" in content:
            written_data["db_config"] = content

    assert "db_config" in written_data
    db_config = yaml.safe_load(written_data["db_config"])
    assert db_config["db_type"] == "custom"
    assert db_config["connector_class"] == "my_package.connectors.CustomDB"
    assert db_config["dialect"] == "custom_sql"

    # Falls back cleanly to base model config (query_data_api) with empty datasource_references
    assert "model_config" in written_data
    model_config = yaml.safe_load(written_data["model_config"])
    assert model_config["generator"] == "query_data_api"
    assert model_config["context"]["datasource_references"] == {}


def test_get_db_generator_plugin_cwd_fallback(tmp_path, monkeypatch):
    real_tmp = os.path.abspath(os.path.realpath(str(tmp_path)))
    plugin_file = tmp_path / "uvx_cwd_plugin.py"
    plugin_file.write_text(
        textwrap.dedent("""\
        class MockCwdGenerator:
            SOURCE_TYPE = "cwd_engine"
            def __init__(self, params):
                self.params = params

        CUSTOM_GENERATORS = {"cwd_engine": MockCwdGenerator}
    """)
    )

    monkeypatch.chdir(real_tmp)
    clean_path = [
        p
        for p in sys.path
        if p not in ("", ".") and os.path.abspath(os.path.realpath(p)) != real_tmp
    ]
    monkeypatch.setattr(sys, "path", clean_path)
    monkeypatch.setenv("AUTOCTX_CUSTOM_GENERATORS", "uvx_cwd_plugin")

    try:
        gen = _get_db_generator({"type": "cwd_engine"})
        assert gen.__class__.__name__ == "MockCwdGenerator"
        assert sys.path[-1] == real_tmp
    finally:
        sys.modules.pop("uvx_cwd_plugin", None)


def test_get_db_generator_plugin_cwd_already_in_sys_path_does_not_duplicate(
    tmp_path, monkeypatch
):
    real_tmp = os.path.abspath(os.path.realpath(str(tmp_path)))
    monkeypatch.chdir(real_tmp)
    monkeypatch.setenv("AUTOCTX_CUSTOM_GENERATORS", "missing_plugin_xyz")

    for existing_entry in (real_tmp, "", "."):
        path_with_cwd = [existing_entry]
        monkeypatch.setattr(sys, "path", path_with_cwd)
        with pytest.raises(RuntimeError, match="missing_plugin_xyz"):
            _get_db_generator({"type": "custom"})
        assert sys.path == [existing_entry]


def test_get_db_generator_plugin_transitive_import_error_does_not_mutate_sys_path(
    tmp_path, monkeypatch
):
    real_tmp = os.path.abspath(os.path.realpath(str(tmp_path)))
    pkg_dir = os.path.join(real_tmp, "pkg_on_path")
    other_cwd = os.path.join(real_tmp, "other_cwd")
    os.makedirs(pkg_dir)
    os.makedirs(other_cwd)
    with open(os.path.join(pkg_dir, "broken_dep_plugin.py"), "w") as f:
        f.write("import missing_third_party_pkg_xyz\n")

    monkeypatch.chdir(other_cwd)
    clean_path = [pkg_dir]
    monkeypatch.setattr(sys, "path", clean_path)
    monkeypatch.setenv("AUTOCTX_CUSTOM_GENERATORS", "broken_dep_plugin")

    try:
        with pytest.raises(RuntimeError, match="missing_third_party_pkg_xyz"):
            _get_db_generator({"type": "custom"})
        assert sys.path == [pkg_dir]
    finally:
        sys.modules.pop("broken_dep_plugin", None)


def test_generate_evalbench_configs_spanner_table_ids_from_experiment_state_md(
    tmp_path,
):
    tools_yaml, exp_dir, dataset_json = _write_spanner_workspace(
        tmp_path,
        graph_ids_line=(
            '- **Graph Ids**: ["FraudGraph"]\n'
            '- **Table Ids**: ["accounts", "merchants", "transactions"]'
        ),
    )
    out_dir = exp_dir / "hillclimb" / "v1" / "eval"

    generate_evalbench_configs(
        output_dir=str(out_dir),
        dataset_path=str(dataset_json),
        context_set_id="projects/test-project/locations/us-central1/contextSets/context-123",
        toolbox_config_path=str(tools_yaml),
        toolbox_source_name="spanner-source",
    )

    db_ref = _spanner_db_reference(out_dir)
    assert db_ref["graph_ids"] == ["FraudGraph"]
    assert db_ref["table_ids"] == ["accounts", "merchants", "transactions"]


def test_generate_evalbench_configs_postgres_table_ids_from_experiment_state_md(
    tmp_path,
):
    ce_dir = tmp_path / ".context-engineering"
    exp_dir = ce_dir / "experiments" / "pg_exp"
    (exp_dir / "hillclimb").mkdir(parents=True)
    tools_yaml = ce_dir / "tools.yaml"
    tools_yaml.write_text(
        textwrap.dedent("""\
            kind: source
            name: pg-source
            type: cloud-sql-postgres
            project: test-project
            region: europe-west4
            instance: test-instance
            database: validation_db
        """)
    )
    (exp_dir / "hillclimb" / "experiment_state.md").write_text(
        textwrap.dedent("""\
            # Hill-Climbing Experiment: pg_exp

            ## Active Database
            - **Source Name**: pg-source
            - **Type**: cloud-sql-postgres
            - **Table Ids**: [public.accounts, public.transactions]
        """)
    )
    dataset_json = exp_dir / "dataset.json"
    dataset_json.write_text(
        json.dumps(
            [
                {
                    "id": "1",
                    "database": "validation_db",
                    "nlq": "q",
                    "golden_sql": "SELECT 1",
                }
            ]
        )
    )
    out_dir = exp_dir / "hillclimb" / "v1" / "eval"
    generate_evalbench_configs(
        output_dir=str(out_dir),
        dataset_path=str(dataset_json),
        context_set_id="projects/test-project/locations/us-central1/contextSets/ctx",
        toolbox_config_path=str(tools_yaml),
        toolbox_source_name="pg-source",
    )
    model_config = yaml.safe_load(
        (out_dir / "eval_configs" / "model_config.yaml").read_text()
    )
    db_ref = model_config["context"]["datasource_references"]["cloud_sql_reference"][
        "database_reference"
    ]
    assert db_ref["table_ids"] == ["public.accounts", "public.transactions"]


def test_parse_table_ids_placeholders_and_malformed(tmp_path):
    from google.cloud.db_context_enrichment.evaluate.evaluate_generator import (
        _parse_table_ids_from_state_md,
    )

    for placeholder in (
        "(none)",
        "(none — all tables)",
        "(all tables)",
        "(all collections)",
        "all collections",
        "(N/A)",
        "None",
        "[]",
    ):
        p = tmp_path / "state.md"
        p.write_text(f"## Active Database\n- **Table Ids**: {placeholder}\n")
        assert _parse_table_ids_from_state_md(str(p)) is None

    for bad in ("[a, b] (scoped to hot tables)", "| a | b |"):
        p = tmp_path / "bad_state.md"
        p.write_text(f"## Active Database\n- **Table Ids**: {bad}\n")
        with pytest.raises(ValueError, match="Malformed"):
            _parse_table_ids_from_state_md(str(p))

    # Malformed multiline sub-bullet should report the offending sub-bullet text, not ''
    p_bad_bullet = tmp_path / "bad_bullet.md"
    p_bad_bullet.write_text(
        "## Active Database\n- **Table Ids**:\n  - accounts\n  - orders (hot table)\n"
    )
    with pytest.raises(ValueError, match=r"orders \(hot table\)"):
        _parse_table_ids_from_state_md(str(p_bad_bullet))

    # Active Database section wins over stale Notes bullet
    p_sec = tmp_path / "sec_state.md"
    p_sec.write_text(
        "## Notes\n- **Table Ids**: [stale_table]\n\n"
        "## Active Database\n- **Table Ids**: [accounts, orders]\n"
    )
    assert _parse_table_ids_from_state_md(str(p_sec)) == ["accounts", "orders"]


def test_mixed_case_spanner_emits_both_graph_and_table_ids(tmp_path):
    ce_dir = tmp_path / ".context-engineering"
    exp_dir = ce_dir / "experiments" / "sp_exp"
    (exp_dir / "hillclimb").mkdir(parents=True)
    tools_yaml = ce_dir / "tools.yaml"
    tools_yaml.write_text(
        "kind: source\n"
        "name: my-sp\n"
        "type: Spanner\n"
        "project: p1\n"
        "instance: inst1\n"
        "database: db1\n"
    )
    (exp_dir / "hillclimb" / "experiment_state.md").write_text(
        "## Active Database\n"
        "- **Graph Ids**: [fraud_graph]\n"
        "- **Table Ids**: [accounts, transactions]\n"
    )
    dataset_json = exp_dir / "dataset.json"
    dataset_json.write_text(
        json.dumps(
            [{"id": "1", "database": "db1", "nlq": "q", "golden_sql": "SELECT 1"}]
        )
    )
    out_dir = exp_dir / "hillclimb" / "v1" / "eval"
    generate_evalbench_configs(
        output_dir=str(out_dir),
        dataset_path=str(dataset_json),
        context_set_id="projects/p1/locations/us-central1/contextSets/cs1",
        toolbox_config_path=str(tools_yaml),
        toolbox_source_name="my-sp",
    )
    model_cfg = yaml.safe_load(
        (out_dir / "eval_configs" / "model_config.yaml").read_text()
    )
    db_ref = model_cfg["context"]["datasource_references"]["spanner_reference"][
        "database_reference"
    ]
    assert db_ref["graph_ids"] == ["fraud_graph"]
    assert db_ref["table_ids"] == ["accounts", "transactions"]


def test_alloydb_and_mysql_table_ids_end_to_end(tmp_path):
    ce_dir = tmp_path / ".context-engineering"
    exp_dir = ce_dir / "experiments" / "rel_exp"
    (exp_dir / "hillclimb").mkdir(parents=True)
    tools_yaml = ce_dir / "tools.yaml"
    tools_yaml.write_text(
        "kind: source\n"
        "name: my-alloy\n"
        "type: alloydb-postgres\n"
        "project: p1\n"
        "region: us-central1\n"
        "cluster: c1\n"
        "instance: i1\n"
        "database: db1\n"
        "---\n"
        "kind: source\n"
        "name: my-mysql\n"
        "type: cloud-sql-mysql\n"
        "project: p1\n"
        "region: us-central1\n"
        "instance: i2\n"
        "database: shop\n"
    )
    (exp_dir / "hillclimb" / "experiment_state.md").write_text(
        "## Active Database\n- **Table Ids**: [public.orders, items]\n"
    )
    dataset_json = exp_dir / "dataset.json"
    dataset_json.write_text(
        json.dumps(
            [{"id": "1", "database": "db1", "nlq": "q", "golden_sql": "SELECT 1"}]
        )
    )
    out_a = exp_dir / "hillclimb" / "v1" / "eval_a"
    generate_evalbench_configs(
        output_dir=str(out_a),
        dataset_path=str(dataset_json),
        context_set_id="projects/p1/locations/us-central1/contextSets/cs1",
        toolbox_config_path=str(tools_yaml),
        toolbox_source_name="my-alloy",
    )
    cfg_a = yaml.safe_load((out_a / "eval_configs" / "model_config.yaml").read_text())
    assert cfg_a["context"]["datasource_references"]["alloydb"]["database_reference"][
        "table_ids"
    ] == ["public.orders", "items"]

    out_m = exp_dir / "hillclimb" / "v1" / "eval_m"
    generate_evalbench_configs(
        output_dir=str(out_m),
        dataset_path=str(dataset_json),
        context_set_id="projects/p1/locations/us-central1/contextSets/cs1",
        toolbox_config_path=str(tools_yaml),
        toolbox_source_name="my-mysql",
    )
    cfg_m = yaml.safe_load((out_m / "eval_configs" / "model_config.yaml").read_text())
    assert cfg_m["context"]["datasource_references"]["cloud_sql_reference"][
        "database_reference"
    ]["table_ids"] == ["public.orders", "items"]


def test_parse_table_ids_active_db_scoping_and_identifier_edge_cases(tmp_path):
    from google.cloud.db_context_enrichment.evaluate.evaluate_generator import (
        _parse_table_ids_from_state_md,
    )

    # 1. Active Database without Table Ids must NOT fall back to stale Notes
    stale_notes = tmp_path / "stale_notes.md"
    stale_notes.write_text(
        "## Notes\n- **Table Ids**: [stale_table]\n\n"
        "## Active Database\n- **Source Name**: my-db\n",
        encoding="utf-8",
    )
    assert _parse_table_ids_from_state_md(str(stale_notes)) is None

    # 2. Real identifiers starting with nil/null/none, Unicode/#, quoted spaces,
    # and 2-part SQL-quoted identifiers are preserved intact.
    edge_ids = tmp_path / "edge_ids.md"
    edge_ids.write_text(
        "## Active Database\n"
        '- **Table Ids**: [nil-orders, null_events, données, tbl#1, `my table`, "sales"."orders", `sch`.`Orders`]\n',
        encoding="utf-8",
    )
    assert _parse_table_ids_from_state_md(str(edge_ids)) == [
        "nil-orders",
        "null_events",
        "données",
        "tbl#1",
        "my table",
        '"sales"."orders"',
        "`sch`.`Orders`",
    ]


@pytest.mark.parametrize(
    ("source_fields", "state_md", "expected_epm", "expected_runners"),
    [
        (
            {
                "type": "alloydb-postgres",
                "project": "p",
                "region": "us-central1",
                "cluster": "c",
                "instance": "i",
                "database": "db",
            },
            None,
            20,
            2,
        ),
        (
            {
                "type": "cloud-sql-postgres",
                "project": "p",
                "region": "us-central1",
                "instance": "i",
                "database": "db",
            },
            None,
            30,
            5,
        ),
        (
            {
                "type": "cloud-sql-mysql",
                "project": "p",
                "region": "us-central1",
                "instance": "i",
                "database": "db",
            },
            None,
            30,
            5,
        ),
        (
            {"type": "spanner", "project": "p", "instance": "i", "database": "db"},
            None,
            60,
            10,
        ),
        (
            {
                "type": "spanner-postgres",
                "project": "p",
                "instance": "i",
                "database": "db",
            },
            None,
            60,
            10,
        ),
        (
            {"type": "bigquery", "project": "p", "allowedDatasets": ["ds"]},
            "## Active Database\n- **Table Ids**: [orders]\n",
            60,
            10,
        ),
        ({"type": "bigtable", "project": "p", "instance": "i"}, None, 60, 10),
        ({"type": "firestore", "project": "p", "database": "db"}, None, 30, 5),
        ({"type": "custom", "connector_class": "my_pkg.Conn"}, None, 30, 5),
    ],
    ids=[
        "alloydb",
        "cloud-sql-postgres",
        "cloud-sql-mysql",
        "spanner-gsql",
        "spanner-pg",
        "bigquery",
        "bigtable",
        "firestore",
        "custom",
    ],
)
def test_generate_evalbench_configs_per_engine_pacing_defaults(
    tmp_path, source_fields, state_md, expected_epm, expected_runners
):
    tools_yaml = tmp_path / "tools.yaml"
    tools_yaml.write_text(
        yaml.safe_dump({"kind": "source", "name": "src", **source_fields})
    )
    dataset_json = tmp_path / "dataset.json"
    dataset_json.write_text(
        json.dumps(
            [{"id": "1", "database": "db", "nlq": "q", "golden_sql": "SELECT 1"}]
        )
    )
    out_dir = tmp_path / "exp" / "v0" / "eval"
    if state_md:
        (tmp_path / "exp").mkdir(parents=True, exist_ok=True)
        (tmp_path / "exp" / "experiment_state.md").write_text(state_md)

    generate_evalbench_configs(
        output_dir=str(out_dir),
        dataset_path=str(dataset_json),
        context_set_id="projects/p/locations/global/contextSets/ctx-1",
        toolbox_config_path=str(tools_yaml),
        toolbox_source_name="src",
    )

    model_cfg = yaml.safe_load(
        (out_dir / "eval_configs" / "model_config.yaml").read_text()
    )
    run_cfg = yaml.safe_load((out_dir / "eval_configs" / "run_config.yaml").read_text())
    assert model_cfg["execs_per_minute"] == expected_epm
    assert run_cfg["runners"]["sqlgen_runners"] == expected_runners


def test_generate_evalbench_configs_explicit_pacing_overrides(tmp_path):
    tools_yaml = tmp_path / "tools.yaml"
    tools_yaml.write_text(
        yaml.safe_dump(
            {
                "kind": "source",
                "name": "alloydb-src",
                "type": "alloydb-postgres",
                "project": "p",
                "region": "us-central1",
                "cluster": "c",
                "instance": "i",
                "database": "db",
            }
        )
    )
    dataset_json = tmp_path / "dataset.json"
    dataset_json.write_text(
        json.dumps(
            [{"id": "1", "database": "db", "nlq": "q", "golden_sql": "SELECT 1"}]
        )
    )
    out_dir = tmp_path / "out"

    generate_evalbench_configs(
        output_dir=str(out_dir),
        dataset_path=str(dataset_json),
        context_set_id="projects/p/locations/us-central1/contextSets/ctx-1",
        toolbox_config_path=str(tools_yaml),
        toolbox_source_name="alloydb-src",
        execs_per_minute=45,
        sqlgen_runners=6,
    )

    model_cfg = yaml.safe_load(
        (out_dir / "eval_configs" / "model_config.yaml").read_text()
    )
    run_cfg = yaml.safe_load((out_dir / "eval_configs" / "run_config.yaml").read_text())
    db_cfg = yaml.safe_load((out_dir / "eval_configs" / "db_config.yaml").read_text())
    assert model_cfg["execs_per_minute"] == 45
    assert run_cfg["runners"]["sqlgen_runners"] == 6
    assert db_cfg["max_executions_per_minute"] == 180


@pytest.mark.parametrize(
    ("kwargs", "match"),
    [
        ({"execs_per_minute": 0}, "execs_per_minute must be a positive integer"),
        ({"execs_per_minute": True}, "execs_per_minute must be a positive integer"),
        ({"execs_per_minute": 10.5}, "execs_per_minute must be a positive integer"),
        ({"sqlgen_runners": 0}, "sqlgen_runners must be a positive integer"),
        ({"sqlgen_runners": False}, "sqlgen_runners must be a positive integer"),
        ({"sqlgen_runners": 2.5}, "sqlgen_runners must be a positive integer"),
    ],
)
def test_generate_evalbench_configs_rejects_invalid_pacing(tmp_path, kwargs, match):
    out_dir = tmp_path / "out"
    with pytest.raises(ValueError, match=match):
        generate_evalbench_configs(
            output_dir=str(out_dir),
            dataset_path=str(tmp_path / "missing_dataset.json"),
            context_set_id="ctx",
            toolbox_config_path=str(tmp_path / "missing_tools.yaml"),
            toolbox_source_name="src",
            **kwargs,
        )
    assert not (out_dir / "eval_configs").exists()


def test_generate_evalbench_configs_custom_tools_yaml_execs_per_minute_passthrough(
    tmp_path,
):
    dataset_json = tmp_path / "dataset.json"
    dataset_json.write_text(
        json.dumps(
            [{"id": "1", "database": "db", "nlq": "q", "golden_sql": "SELECT 1"}]
        )
    )
    tools_yaml = tmp_path / "tools.yaml"
    tools_yaml.write_text(
        yaml.safe_dump(
            {
                "kind": "source",
                "name": "custom-src",
                "type": "custom",
                "generator_class": "my_pkg.Gen",
                "execs_per_minute": 45,
            }
        )
    )

    out_passthrough = tmp_path / "passthrough"
    generate_evalbench_configs(
        output_dir=str(out_passthrough),
        dataset_path=str(dataset_json),
        context_set_id="ctx",
        toolbox_config_path=str(tools_yaml),
        toolbox_source_name="custom-src",
    )
    assert (
        yaml.safe_load(
            (out_passthrough / "eval_configs" / "model_config.yaml").read_text()
        )["execs_per_minute"]
        == 45
    )

    out_override = tmp_path / "override"
    generate_evalbench_configs(
        output_dir=str(out_override),
        dataset_path=str(dataset_json),
        context_set_id="ctx",
        toolbox_config_path=str(tools_yaml),
        toolbox_source_name="custom-src",
        execs_per_minute=15,
    )
    assert (
        yaml.safe_load(
            (out_override / "eval_configs" / "model_config.yaml").read_text()
        )["execs_per_minute"]
        == 15
    )

    tools_yaml.write_text(
        yaml.safe_dump(
            {
                "kind": "source",
                "name": "custom-src",
                "type": "custom",
                "generator_class": "my_pkg.Gen",
                "execs_per_minute": 0,
            }
        )
    )
    with pytest.raises(ValueError, match="execs_per_minute must be a positive integer"):
        generate_evalbench_configs(
            output_dir=str(tmp_path / "bad"),
            dataset_path=str(dataset_json),
            context_set_id="ctx",
            toolbox_config_path=str(tools_yaml),
            toolbox_source_name="custom-src",
        )
