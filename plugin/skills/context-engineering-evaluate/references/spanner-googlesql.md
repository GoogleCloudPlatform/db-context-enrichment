## Spanner GoogleSQL

**Required properties from the `kind: source` block in `tools.yaml`:**
- Source Type (`type: spanner`)
- Google Cloud Project ID (`project_id`)
- Instance ID (`instance_id`)
- Database Name (`database_name`)
- *(Optional)* Dialect (`dialect: GOOGLESQL`, defaults to GoogleSQL if omitted)
- *(Optional)* Graph IDs (`Graph Ids` in `experiment_state.md`)
- *(Optional)* Table IDs (`Table Ids` in `experiment_state.md` — `TableName` or `schema.TableName`, emitted as `database_reference.table_ids`)

**EvalBench Database Config Spec (`db_config.yaml`):**

```yaml
db_type: spanner
dialect: spanner_gsql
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
        engine: GOOGLE_SQL
        project_id: <project_id>
        instance_id: <instance_id>
        database_id: <database_name>
        graph_ids:
          - <graph_name_1>
          - <graph_name_2>
      agent_context_reference:
        context_set_id: <context_set_id>
```

For Spanner Graph (when `Graph Ids` is configured in `experiment_state.md`), `generate_evalbench_configs` captures those values in `graph_ids`.
