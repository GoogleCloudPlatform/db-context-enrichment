## AlloyDB Postgres

**Required Information:**
- Data Source Name (e.g., `alloydb`; keep ≤ 7 chars for MCP tool-name compatibility)
- Google Cloud Project ID
- Region
- Cluster ID
- Instance ID
- Database Name

**Template:**

```yaml
kind: source
name: <data_source_name>
type: alloydb-postgres
project: <project_id>
region: <region>
cluster: <cluster_id>
instance: <instance_id>
database: <database_name>
# Optional: set ipType to PRIVATE or PSC when the instance does not use PUBLIC IP (defaults to PUBLIC). Note: EvalBench <=1.23.0 connects over public IP only.
# ipType: PRIVATE
---
kind: tool
name: <data_source_name>-list-schemas
type: postgres-list-tables
source: <data_source_name>
description: |
  Use this tool to list tables and their schemas in the <data_source_name> database.

  Progressive Schema Discovery (Recommended):
  1) Fetch structure first (output_format='simple'),
  2) Go deep on specific parts if interested,
  3) Use batching if info is too large.

  Scope:
  - The tool can fetch system/extension schemas. Agents should ignore them and focus on user data.

  Behavior:
  - Omit 'table_names' to fetch all tables.
  - Omit 'output_format' for detailed schema (default).
---
kind: tool
name: <data_source_name>-execute-sql
type: postgres-execute-sql
source: <data_source_name>
description: Use this tool to execute SQL statements against the <data_source_name> database.
```
