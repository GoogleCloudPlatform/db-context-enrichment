# Continuous Context Engineering (Headless CI/CD & Production Feedback Loop)

Interactive sessions with this plugin already upload Context Sets through the
remote Context Set MCP server (`ctxset` in `plugin/mcp.json`) and run holdout
generalizability gating via [holdout-evaluation.md](holdout-evaluation.md). This
guide extends that workflow to **unattended / headless CI/CD pipelines** (such
as GitHub Actions or Cloud Build) where no interactive MCP client is running, so
schema migrations, renamed columns, and evolving business metrics are caught
automatically before they degrade query accuracy.

> [!IMPORTANT]
> Interactive agents must **never** execute `examples/ci/context_set_mcp_upload.py`
> themselves (see [ctxset-mcp-protocol.md](ctxset-mcp-protocol.md)). Interactive
> sessions always use the registered `ctxset` MCP tools; agents may only
> reference or copy/adapt the `examples/ci/` files into a CI workflow template.

## Lifecycle Loop

```text
[1. Schema / PR or Nightly Trigger]
        │  DDL migration PR, metric change, or scheduled check
        ▼
[2. Staging Draft Upload & EvalBench Regression Gate (evaluate job)]
        │  upload(<context_set_id>_draft, runs validate_context_set, omits databases)
        │  -> poll get_operation -> clear reports dir -> uvx google-evalbench@1.19.0
        │  -> check-gate (fail-closed MIN_HOLDOUT_ACCURACY on summary.csv)
        │  -> delete staging <context_set_id>_draft
        ▼
[3. Headless Promotion on main Merge (promote job, environment: production)]
        │  Separate prod WIF SA (assertion.ref == 'refs/heads/main')
        │  upload(<context_set_id>, --preserve-databases)
        │  -> merges existing databases -> poll get_operation(done: true)
        ▼
[4. Production Telemetry Harvesting]
        │  Mine QueryData responses for disambiguation_question,
        │  query_execution_error, and unexpected zero-row queries
        │  -> curate verified Q->SQL pairs into dataset/golden.json
        │  -> run clone-mode interactive hillclimb and commit updated Context Set
```

## Headless Upload via Knowledge Catalog Managed Context Sets MCP

Unattended CI/CD jobs call the same remote Knowledge Catalog Managed Context Sets MCP
endpoint documented in [ctxset-mcp-protocol.md](ctxset-mcp-protocol.md):

- **Separate staging vs. production WIF identities**: Split CI into two jobs so
  unreviewed PR code never holds production `roles/dataplex.catalogEditor`
  credentials:
  - **`evaluate` job** (PRs from same-repo branches, `main` pushes, nightly
    schedules): authenticates via a staging/non-prod Workload Identity
    Federation (WIF) service account, checks out trusted CI scripts from the
    default branch, validates the candidate Context Set with
    `validate_context_set`, uploads `<context_set_id>_draft` to a non-prod
    project, runs EvalBench, and enforces `check-gate`.
  - **`promote` job** (`push` to `main` only, `needs: evaluate`, protected
    GitHub `environment: production`): authenticates via a separate production
    WIF service account whose WIF provider attribute condition enforces
    `assertion.ref == 'refs/heads/main'` (or
    `assertion.environment == 'production'`).
- **Auth, OAuth scopes, & IAM**: Obtain an OAuth 2.0 bearer token via
  Application Default Credentials (WIF writing `GOOGLE_APPLICATION_CREDENTIALS`
  in CI, or local ADC). When a single job shares WIF ADC across EvalBench
  (`QueryData` / Vertex AI) and Knowledge Catalog MCP, use scope
  `https://www.googleapis.com/auth/cloud-platform` (matching
  `plugin/gemini-extension.json` and `docs/development.md`); a standalone
  upload-only job (such as `promote`) can scope tokens narrowly to
  `https://www.googleapis.com/auth/dataplex.read-write` (or
  `https://www.googleapis.com/auth/dataplex.readonly` for read-only checks).
  Grant least-privilege IAM roles: `roles/dataplex.catalogEditor` (or
  `roles/dataplex.catalogAdmin`), `roles/mcp.toolUser`, and
  `roles/serviceusage.serviceUsageConsumer` (plus read-only DB access,
  `roles/geminidataanalytics.queryDataUser`, and `roles/aiplatform.user` on the
  `evaluate` job's staging SA).
- **No server-side versioning**: `upload_context_set` overwrites in place. Keep
  canonical Context Set JSON files in Git (exported from the winning
  `hillclimb/v<N>/context_set_v<N>.json` snapshot) so every release is auditable
  and revertible.
- **Draft-first safety, concurrency, & cleanup**: Serialize runs with a
  workflow-level `concurrency:` group (`cancel-in-progress: false`) so
  overlapping runs never race on `<context_set_id>_draft`. Always evaluate
  candidate changes against `<context_set_id>_draft` (omitting `databases` so
  drafts stay hidden in Cloud Console Database Studio), clear `EVAL_REPORTS_DIR`
  before EvalBench, enforce `check-gate` against `summary.csv`
  (`correct_results_count / total_results_count`), and clean up
  `<context_set_id>_draft` whenever draft upload ran. Promote to
  `<context_set_id>` only on `main` merge after `evaluate` passes, passing
  `--databases-json` and `--preserve-databases` so new production sets are
  linked in Database Studio and existing `databases` from `get_context_set` are
  preserved.
- **Regression threshold (`MIN_HOLDOUT_ACCURACY`)**: The CI template defaults to
  `MIN_HOLDOUT_ACCURACY=0.90` as a stricter regression floor for already
  deployed Context Sets, whereas interactive `evaluate_generalizability` uses
  `tuning_target - 0.15` (`0.85` at the default `1.0` tuning target) alongside a
  pooled two-proportion z-test and `N_test >= 45` power check. Adjust
  `MIN_HOLDOUT_ACCURACY` to match your domain baseline, and optionally pass
  `--min-sample-size 45` to `check-gate` to require a powered holdout set.
- **Poll gate**: Poll `get_operation(projectId, location, operationId)` every
  `>= 5s` (5-minute ceiling) until `done: true` before invoking EvalBench or
  switching production traffic.

## Harvesting Production Misses

Capture anonymized QueryData failure signals (never log PII or parameterized
secure view claim values) and feed them back into clone-mode hill-climbing:

1. **`disambiguation_question` spikes**: Identify recurring ambiguous terms and
   add a canonical Template, Facet, or Value Search defining the organization's
   default meaning.
2. **`query_execution_error` events**: Catch schema drift (renamed/dropped
   columns, type changes) or dialect errors immediately and regenerate affected
   context items via bulk update or clone-mode hillclimb.
3. **Unexpected zero-row queries**: Inspect `generated_query` for casing or
   value-format mismatches (for example, `'Czech Republic'` vs
   `'Czech_Republic'`) and add a Value Search query.

See [`examples/ci/README.md`](https://github.com/GoogleCloudPlatform/db-context-enrichment/blob/main/examples/ci/README.md),
[`examples/ci/context-set-ci.yaml`](https://github.com/GoogleCloudPlatform/db-context-enrichment/blob/main/examples/ci/context-set-ci.yaml),
and [`examples/ci/context_set_mcp_upload.py`](https://github.com/GoogleCloudPlatform/db-context-enrichment/blob/main/examples/ci/context_set_mcp_upload.py)
for the drop-in `.context-engineering/ci/` workflow blueprint.
