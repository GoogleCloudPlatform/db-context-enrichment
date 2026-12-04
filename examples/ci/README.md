# Headless CI/CD Context Set Regression Gate & Uploader

Example CI/CD assets for validating, evaluating, and promoting Knowledge Catalog Context Sets automatically on schema migrations, Context Set PRs, and nightly drift checks.

Copy `context-set-ci.yaml` into `.github/workflows/context-set-ci.yaml` and `context_set_mcp_upload.py` into `.context-engineering/ci/context_set_mcp_upload.py` on your default branch first so PR checks execute the reviewed script.

> [!IMPORTANT]
> `context_set_mcp_upload.py` is strictly for **unattended CI/CD pipelines** where no interactive MCP client is running. Interactive agent sessions must always use the registered `ctxset` MCP tools (see [`ctxset-mcp-protocol.md`](../../plugin/skills/context-engineering-workflow/references/ctxset-mcp-protocol.md)).

## Architecture

`context_set_mcp_upload.py` is a thin wrapper around the package's existing dependencies (`fastmcp.Client` with `StreamableHttpTransport`, `google.auth`, `validate_context_set`, and `result_reader.read_summary_rows`).

The workflow splits into two jobs with separate Workload Identity Federation (WIF) identities so unreviewed PR code never holds production `roles/dataplex.catalogEditor` credentials:

1. **`evaluate` (PRs from same-repo branches, `main`, nightly):** Validates the candidate JSON via `validate_context_set`, uploads `<CONTEXT_SET_ID>_draft` to staging (omitting `databases` so drafts stay hidden in Database Studio), runs `uvx google-evalbench@1.19.0`, enforces `MIN_HOLDOUT_ACCURACY` on `summary.csv`, and deletes the staging draft.
2. **`promote` (`push` to `main` only, `environment: production`):** Runs under a dedicated production WIF identity (restricted via `assertion.ref == 'refs/heads/main'`) and uploads to `<CONTEXT_SET_ID>` with `--preserve-databases` so existing database associations are kept.

## Required IAM & Repository Configuration

- **Staging WIF SA (`evaluate`):** `roles/dataplex.catalogEditor` (staging project), `roles/mcp.toolUser`, `roles/serviceusage.serviceUsageConsumer`, `roles/geminidataanalytics.queryDataUser`, `roles/aiplatform.user`, and read-only staging DB access.
- **Production WIF SA (`promote`):** `roles/dataplex.catalogEditor` (or `roles/dataplex.catalogAdmin`), `roles/mcp.toolUser`, and `roles/serviceusage.serviceUsageConsumer`.
- **GitHub Variables:** `GCP_STAGING_PROJECT_ID`, `GCP_PROD_PROJECT_ID`, `CONTEXT_SET_LOCATION`, `CONTEXT_SET_ID`, and optional `CONTEXT_SET_FILE`, `CONTEXT_SET_DATABASES_JSON`, `EVAL_RUN_CONFIG`, `EVAL_REPORTS_DIR`, `EVAL_METRIC_NAME`, `MIN_HOLDOUT_ACCURACY`, `CTXENG_PKG_SPEC`.
- **GitHub Secrets:** `GCP_STAGING_WIF_PROVIDER`, `GCP_STAGING_CI_SERVICE_ACCOUNT`, `GCP_PROD_WIF_PROVIDER`, `GCP_PROD_CI_SERVICE_ACCOUNT`.

## CLI Usage

```bash
# Upload a staging draft (validates schema first via validate_context_set)
uv run --no-project --with google-cloud-db-context-engineering \
  python .context-engineering/ci/context_set_mcp_upload.py upload \
    --project "${GCP_STAGING_PROJECT_ID}" \
    --location "${CONTEXT_SET_LOCATION}" \
    --context-set-id "${CONTEXT_SET_ID}_draft" \
    --payload-file .context-engineering/context_set.json

# Check EvalBench holdout accuracy gate
uv run --no-project --with google-cloud-db-context-engineering \
  python .context-engineering/ci/context_set_mcp_upload.py check-gate \
    --reports-dir .context-engineering/ci/eval_reports \
    --metric-name llmrater \
    --min-accuracy 0.90

# Promote to production while preserving existing database associations
uv run --no-project --with google-cloud-db-context-engineering \
  python .context-engineering/ci/context_set_mcp_upload.py upload \
    --project "${GCP_PROD_PROJECT_ID}" \
    --location "${CONTEXT_SET_LOCATION}" \
    --context-set-id "${CONTEXT_SET_ID}" \
    --payload-file .context-engineering/context_set.json \
    --databases-json "${CONTEXT_SET_DATABASES_JSON}" \
    --preserve-databases

# Delete a temporary draft (idempotent with --ignore-not-found)
uv run --no-project --with google-cloud-db-context-engineering \
  python .context-engineering/ci/context_set_mcp_upload.py delete \
    --project "${GCP_STAGING_PROJECT_ID}" \
    --location "${CONTEXT_SET_LOCATION}" \
    --context-set-id "${CONTEXT_SET_ID}_draft" \
    --ignore-not-found
```
