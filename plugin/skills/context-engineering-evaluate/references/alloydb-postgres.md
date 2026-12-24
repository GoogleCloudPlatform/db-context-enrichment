## AlloyDB Postgres

**Required properties from the `kind: source` block in `tools.yaml`:**
- Source Type (`type: alloydb-postgres`)
- Google Cloud Project ID (`project`)
- Region (`region`)
- Cluster ID (`cluster`)
- Instance ID (`instance`)
- Database Name (`database`)

**Optional properties:**
- Database User (`user`) and Password (`password`) — provide **both** for password auth, or omit **both** for IAM / ADC authentication (recommended). When omitted, `generate_evalbench_configs` omits `user_name` and `password` from `db_config.yaml` so EvalBench authenticates with ADC.
- Table IDs (`Table Ids` in `experiment_state.md` — `table` defaulting to `public`, or `schema.table`, emitted as `database_reference.table_ids`)

**EvalBench Database Config Spec (`db_config.yaml`):**

```yaml
db_type: alloydb
dialect: postgres
database_name: <database>
database_path: projects/<project>/locations/<region>/clusters/<cluster>/instances/<instance>
max_executions_per_minute: 180
nl_config: ""
# Included only when user/password are explicitly set in tools.yaml (omit for ADC):
# user_name: <user>
# password: <password>
```
