import json
import os
from typing import Annotated

from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from pydantic import Field, PositiveInt

from google.cloud.db_context_enrichment.common import (
    context_mutator,
    context_validator,
)
from google.cloud.db_context_enrichment.dataset import (
    dataset_generator,
    dataset_splitter,
)
from google.cloud.db_context_enrichment.evaluate import (
    evaluate_generator,
    generalizability,
    result_reader,
)

mcp = FastMCP("Context Engineering Agent MCP")


@mcp.tool
async def generate_dataset(
    dataset_entries_json: str,
    output_file_path: str,
    overwrite: bool = False,
    merge: bool = False,
) -> str:
    """
    Validates a list of evaluation dataset entries and saves them to a JSON file. This is the REQUIRED tool for generating 'golden' datasets.

    CRITICAL: Any request to generate an evaluation dataset MUST follow the "context-engineering-workflow" skill.
    Do NOT use generic file-writing tools to save the golden dataset. Using this tool is the final step of the dataset generation workflow.

    The workflow REQUIRES the following steps BEFORE calling this tool:
    1. Activate the `context-engineering-workflow` skill.
    2. Read the `context-engineering-dataset-generation` skill's `SKILL.md` for the full procedure.
    3. Generate mandatory audit reports (evalset_environment_inputs.md, evalset_gen_plan.md, evalset_report_pair_level.md, evalset_report_dataset_level.md) as specified in the workflow. These files are required for the verification process to pass.

    Args:
        dataset_entries_json: A JSON string representing a list of dataset items.
                             Each item should have "id", "database", "nlq", and "golden_sql" keys.
                             Example: '[{"id": "eval_001", "database": "my_db", "nlq": "Count users", "golden_sql": "SELECT COUNT(*) FROM users"}]'
        output_file_path: The absolute path where the dataset JSON file should be saved.
        overwrite: If True, explicitly replace an existing non-empty dataset file.
        merge: If True, append new entries and update matching IDs in an existing dataset file. Mutually exclusive with overwrite=True.

    Returns:
        A status message with the target file path and entry counts, or an error.
    """
    result = await dataset_generator.generate_dataset(
        dataset_entries_json,
        output_file_path,
        overwrite=overwrite,
        merge=merge,
    )
    if result.startswith("Error saving dataset:"):
        raise ToolError(result)
    return result


@mcp.tool
async def split_dataset(
    golden_dataset_path: str,
    output_dir: str,
    hillclimb_ratio: float = 0.7,
    min_holdout_size: int = 45,
    previous_holdout_path: str | None = None,
) -> str:
    """Splits a golden dataset into Hillclimbing and Holdout splits.

    Strictly enforces that every normalized SQL query template (key) in Holdout (holdout.json)
    is also included in Hillclimbing (hillclimb.json) with different natural language phrasings and parameters.
    Enforces a minimum holdout set size (default: 45, default ratio: 0.7, e.g., 105 Hillclimbing / 45 Holdout for 150 items).
    Saves internal partitions to <output_dir>/splits/hillclimb.json and <output_dir>/splits/holdout.json.

    Args:
        golden_dataset_path: The absolute path to the golden dataset JSON file.
        output_dir: Output directory where splits/hillclimb.json and splits/holdout.json are saved.
        hillclimb_ratio: Ratio of data for hillclimbing (default: 0.7).
        min_holdout_size: Minimum required items for holdout split (default: 45; if the user explicitly requested a small custom dataset of N < 150 items, pass max(1, round(N * (1 - hillclimb_ratio)))).
        previous_holdout_path: Optional path to a parent experiment's `splits/holdout.json` when splitting an expanded dataset in a cloned experiment (also auto-detected from `experiment_state.md` if omitted) so previously inspected holdout items are routed to `hillclimb.json` and `holdout.json` is drawn from fresh variations.

    Returns:
        A concise summary message confirming the split creation.
    """
    return await dataset_splitter.split_dataset(
        golden_dataset_path,
        output_dir,
        hillclimb_ratio,
        min_holdout_size,
        previous_holdout_path=previous_holdout_path,
    )


@mcp.tool
def evaluate_generalizability(
    dev_passed: int,
    dev_total: int,
    test_passed: int,
    test_total: int,
    tuning_target: float = 1.0,
    diagnosis: str | None = None,
    recommended_action: str | None = None,
    next_step: str | None = None,
    failure_breakdown_md: str | None = None,
    actionable_recommendations_md: str | None = None,
    tldr_summary: str | None = None,
    tldr_next_steps: str | None = None,
    report_output_path: str | None = None,
    context_set_id: str | None = None,
    context_file: str | None = None,
) -> str:
    """Evaluates generalizability across hillclimbing and holdout splits.

    Calculates a two-proportion pooled z-test, checks whether both hillclimbing and holdout
    accuracy meet the minimum target threshold (`tuning_target - 0.15`, i.e., 85% when tuning_target=1.0),
    derives the verdict (PASS, INVESTIGATE, INCONCLUSIVE), and returns the formatted
    On-Screen Summary Card and `final_evaluation_report.md` content (writing the report to
    `report_output_path` if provided).

    Args:
        dev_passed: Number of passed queries in Hillclimbing Questions.
        dev_total: Total queries in Hillclimbing Questions (N_dev).
        test_passed: Number of passed queries in Holdout Questions.
        test_total: Total queries in Holdout Questions (N_test).
        tuning_target: Target accuracy for hillclimbing (default: 1.0). Minimum accuracy for PASS is `tuning_target - 0.15`.
        diagnosis: Optional specific diagnosis text for the On-Screen Summary Card.
        recommended_action: Optional recommended action text for the On-Screen Summary Card.
        next_step: Optional immediate next step text for the On-Screen Summary Card.
        failure_breakdown_md: Optional markdown for Section 3 (Holdout Set Failure Breakdown) of `final_evaluation_report.md`.
        actionable_recommendations_md: Optional markdown for Section 1 (Actionable Recommendations) of `final_evaluation_report.md`.
        tldr_summary: Optional TL;DR summary line for `final_evaluation_report.md`.
        tldr_next_steps: Optional TL;DR next steps line for `final_evaluation_report.md`.
        report_output_path: Optional path to write `final_evaluation_report.md` directly to disk.
        context_set_id: Optional full ContextSet resource name of the candidate hill-climbing iteration.
        context_file: Optional filename of the candidate ContextSet JSON file.

    Returns:
        The markdown string for the On-Screen Summary Card and `final_evaluation_report.md`.
    """
    stats = generalizability.calculate_z_test(
        dev_passed,
        dev_total,
        test_passed,
        test_total,
        tuning_target=tuning_target,
    )
    card = generalizability.format_on_screen_card(
        stats,
        diagnosis,
        recommended_action,
        next_step,
        context_set_id,
        context_file,
    )
    report = generalizability.format_final_evaluation_report(
        stats,
        failure_breakdown_md,
        actionable_recommendations_md,
        tldr_summary,
        tldr_next_steps,
        context_set_id,
        context_file,
    )
    if report_output_path:
        abs_report_path = os.path.abspath(report_output_path)
        os.makedirs(os.path.dirname(abs_report_path), exist_ok=True)
        with open(abs_report_path, "w", encoding="utf-8") as f:
            f.write(report)
    return f"### On-Screen Summary Card\n\n{card}\n\n---\n\n### Content for `final_evaluation_report.md`\n\n{report}"


@mcp.tool
def generate_evalbench_configs(
    output_dir: str,
    dataset_path: str,
    context_set_id: str,
    toolbox_config_path: str,
    toolbox_source_name: str,
    execs_per_minute: Annotated[
        PositiveInt | None,
        Field(
            description=(
                "Optional positive integer override for `execs_per_minute` in "
                "`model_config.yaml`. Omit to use the engine-specific default "
                "(20 for AlloyDB, 30 for Cloud SQL/Firestore, 60 for "
                "Spanner/BigQuery/Bigtable). Warning: overriding above the "
                "engine default can trigger database or API rate limits (HTTP 429)."
            )
        ),
    ] = None,
    sqlgen_runners: Annotated[
        PositiveInt | None,
        Field(
            description=(
                "Optional positive integer override for `runners.sqlgen_runners` "
                "in `run_config.yaml`. Omit to use the engine-specific default "
                "(2 for AlloyDB, 5 for Cloud SQL/Firestore, 10 for "
                "Spanner/BigQuery/Bigtable). Warning: overriding above the "
                "engine default can exceed database or API concurrency limits."
            )
        ),
    ] = None,
) -> str:
    """
    Generates Evalbench YAML configurations and converts the user-facing golden dataset to be compatible for evaluation, saving all files directly to disk.

    This tool writes the following files inside `<output_dir>/eval_configs/`:
    - `db_config.yaml`
    - `model_config.yaml`
    - `run_config.yaml`
    - `llmrater_config.yaml`
    - `golden_queries.json` (converted to EvalBench internal format)

    The generated `run_config.yaml` also points evalbench at
    `<output_dir>/eval_reports/` for its results.

    Args:
        output_dir: Directory (absolute or workspace-relative) where the eval configs and reports should live. Created if missing.
        dataset_path: The absolute path to the golden dataset file in the simplified user-facing format (JSON list of objects with keys: "id", "database", "nlq", "golden_sql").
        context_set_id: Full ContextSet resource name to evaluate against.
        toolbox_config_path: The absolute path to the tools.yaml configuration file.
        toolbox_source_name: The name of the database source to use inside tools.yaml. The underlying source block must use a supported 'type' (alloydb-postgres, bigquery, bigtable, cloud-sql-mysql, cloud-sql-postgres, firestore, spanner, spanner-postgres, or custom).
        execs_per_minute: Optional positive integer override for `execs_per_minute` in `model_config.yaml`.
        sqlgen_runners: Optional positive integer override for `runners.sqlgen_runners` in `run_config.yaml`.

    Returns:
        A message indicating that the configuration files were successfully created, with a pacing warning when custom overrides are supplied.
    """
    evaluate_generator.generate_evalbench_configs(
        output_dir,
        dataset_path,
        context_set_id,
        toolbox_config_path,
        toolbox_source_name,
        execs_per_minute=execs_per_minute,
        sqlgen_runners=sqlgen_runners,
    )
    message = f"Successfully generated all configs for evaluation in {output_dir}/eval_configs/"
    overrides = []
    if execs_per_minute is not None:
        overrides.append(f"execs_per_minute={execs_per_minute}")
    if sqlgen_runners is not None:
        overrides.append(f"sqlgen_runners={sqlgen_runners}")
    if overrides:
        message += (
            f" Warning: custom pacing override applied ({', '.join(overrides)}); "
            "values above engine defaults may trigger database or API rate limits (HTTP 429)."
        )
    return message


@mcp.tool
def mutate_context_set(
    file_path: str,
    mutations_json: str,
) -> str:
    """
    Apply structural mutations to an existing ContextSet JSON file.

    Parameters:
    - file_path (str): The absolute path to the ContextSet file.
    - mutations_json (str): A JSON string representing a list of mutations.
      Each mutation must contain:
      - 'operation': "add", "delete", or "update"
      - 'type': "template", "facet", or "value_search"
      - 'identifier' (dict): Required for "delete" and "update" to find the target item (e.g., {"nl_query": "What are all users?"}).
      - 'value' (dict): Required for "add" and "update".
        - For "add": Must be the FULL item body. Follow the formatting guidance in the `context-engineering-generation-guide` skill to produce well-formed content.
        - For "update": Can be a PARTIAL body containing only the fields to change (it will be merged with the existing item).

    Example 'mutations_json':
    '[
      {
        "operation": "add",
        "type": "template",
        "value": {
          "nl_query": "How many users registered in 2023?",
          "sql": "SELECT count(*) FROM users WHERE year = 2023",
          "intent": "Count users registered in 2023",
          "manifest": "Count users registered in a given year",
          "parameterized": {
            "parameterized_sql": "SELECT count(*) FROM users WHERE year = $1",
            "parameterized_intent": "Count users registered in $1"
          }
        }
      },
      {
        "operation": "delete",
        "type": "facet",
        "identifier": {"intent": "high price"}
      },
      {
        "operation": "update",
        "type": "facet",
        "identifier": {"intent": "high price"},
        "value": {"sql_snippet": "price > 2000", "intent": "very high price"}
      }
    ]'
    """
    try:
        mutations_data = json.loads(mutations_json)
        if not isinstance(mutations_data, list):
            return "Error applying mutations: mutations_json must be a JSON list."
        mutations = [context_mutator.Mutation(**mut) for mut in mutations_data]
        context_mutator.mutate_context_set(file_path, mutations)
        return f"Successfully applied {len(mutations)} mutations to {file_path}"
    except Exception as e:
        return f"Error applying mutations: {str(e)}"


@mcp.tool
def validate_context_set(file_path: str) -> str:
    """
    Validate a ContextSet JSON file for structural and convention issues. Reports issues only — does not fix them. The caller (agent) is expected to apply fixes via `mutate_context_set`, then re-run validation until `valid` is true.

    Args:
        file_path: Absolute path to the ContextSet file.

    Returns:
        A JSON string of the shape:
          {
            "valid": bool,
            "issues": [
              {
                "location": {"type": "template" | "facet" | "value_search", "index": int} | null,
                "message": str
              },
              ...
            ]
          }
    """
    return json.dumps(context_validator.validate_context_set(file_path), indent=2)


@mcp.tool
async def read_evaluation_result(
    run_folder_path: str, offset: int = 0, batch_size: int = 10
) -> str:
    """Reads evaluation results from a folder and produces a markdown summary.

    Args:
        run_folder_path: The absolute path to the evaluation run result folder, which ends with the eval run job id.
        offset: Offset to start reading failure cases from (default: 0).
        batch_size: Number of failure cases to show in the report (default: 10).

    Returns:
        A string in markdown format containing the summary and failure cases.
    """
    return result_reader.read_eval_results(run_folder_path, offset, batch_size)


if __name__ == "__main__":
    mcp.run()  # Uses STDIO transport by default
