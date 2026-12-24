from typing import Any

import yaml

from .base import BaseDBConfigGenerator


class AlloyDBConfigGenerator(BaseDBConfigGenerator):
    """
    Dedicated generator mapping properties to explicit AlloyDB configuration
    topologies utilized by both EvalBench binaries and GDA Context objects.
    """

    SOURCE_TYPE = "alloydb-postgres"
    DIALECT = "postgres"
    # AlloyDB's ExecuteSql API has a default 100 RPM per-project/region quota,
    # and each QueryData call issues multiple ExecuteSql requests (schema
    # lookup plus query execution). Keep defaults conservative to avoid 429s.
    DEFAULT_EXECS_PER_MINUTE = 20
    DEFAULT_SQLGEN_RUNNERS = 2
    REQUIRED_FIELDS = BaseDBConfigGenerator.REQUIRED_FIELDS | {
        "project",
        "region",
        "cluster",
        "instance",
        "database",
    }

    def __init__(self, params: dict[str, Any]):
        super().__init__(params)
        self.project = params.get("project")
        self.region = params.get("region")
        self.cluster = params.get("cluster")
        self.instance = params.get("instance")
        self.database = params.get("database")
        self.user = params.get("user")
        self.password = params.get("password")

    def generate_db_config(self) -> str:
        db_type = "alloydb"
        db_path = f"projects/{self.project}/locations/{self.region}/clusters/{self.cluster}/instances/{self.instance}"

        db_config = {
            "db_type": db_type,
            "dialect": self.DIALECT,
            "database_name": self.database,
            "database_path": db_path,
            "max_executions_per_minute": 180,
            "nl_config": "",  # Required by evalbench schema
        }
        if self.user:
            db_config["user_name"] = self.user
        if self.password:
            db_config["password"] = self.password
        return yaml.safe_dump(
            db_config, sort_keys=False, default_flow_style=False
        ).strip()

    def build_datasource_reference(self, context_set_id: str) -> dict[str, Any]:
        database_ref: dict[str, Any] = {
            "project_id": self.project,
            "region": self.region,
            "cluster_id": self.cluster,
            "instance_id": self.instance,
            "database_id": self.database,
        }
        if table_ids := self._get_table_ids():
            database_ref["table_ids"] = table_ids
        ref: dict[str, Any] = {
            "alloydb": {
                "database_reference": database_ref,
            }
        }
        if context_set_id:
            ref["alloydb"]["agent_context_reference"] = {
                "context_set_id": context_set_id
            }
        return ref
