## Spanner PostgreSQL

**Required properties from the `kind: source` block in `tools.yaml`:**
- Source Type (`type: spanner`)
- Google Cloud Project ID (`project_id`)
- Instance ID (`instance_id`)
- Database Name (`database_name`)
- Dialect (`dialect: POSTGRESQL`)
- *(Optional)* Table IDs (`Table Ids` in `experiment_state.md` — `table` defaulting to `public`, or `schema.table`, emitted as `database_reference.table_ids`)

**EvalBench Database Config Spec (`db_config.yaml`):**

```yaml
db_type: spanner
dialect: spanner_pg
database_name: <database_name>
database_path: projects/<project_id>/instances/<instance_id>/databases/<database_name>
instance_id: <instance_id>
gcp_project_id: <project_id>
max_executions_per_minute: 100
```

**EvalBench Model Config Spec (`model_config.yaml`):**

```yaml
generator: query_data_api
project_id: <project_id>
location: global
use_rest_api: true
execs_per_minute: 60
context:
  datasource_references:
    spanner_reference:
      database_reference:
        engine: POSTGRESQL
        project_id: <project_id>
        instance_id: <instance_id>
        database_id: <database_name>
      agent_context_reference:
        context_set_id: <context_set_id>
```

