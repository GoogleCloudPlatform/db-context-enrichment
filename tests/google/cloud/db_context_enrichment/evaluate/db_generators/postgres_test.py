import pytest
import yaml

from google.cloud.db_context_enrichment.evaluate.db_generators.postgres import (
    PostgresConfigGenerator,
)


@pytest.fixture
def mock_params():
    return {
        "project": "test-project",
        "region": "us-west1",
        "instance": "test-instance",
        "database": "test-db",
        "user": "test-user",
        "password": "test-password",
    }


def test_generate_db_config(mock_params):
    gen = PostgresConfigGenerator(mock_params)
    db_config_yaml = gen.generate_db_config()

    assert gen.DIALECT == "postgres"

    config = yaml.safe_load(db_config_yaml)
    assert config == {
        "db_type": "postgres",
        "dialect": "postgres",
        "database_name": "test-db",
        "database_path": "test-project:us-west1:test-instance",
        "max_executions_per_minute": 180,
        "user_name": "test-user",
        "password": "test-password",
    }


def test_generate_model_config(mock_params):
    gen = PostgresConfigGenerator(mock_params)
    model_config_yaml = gen.generate_model_config(
        "projects/test-project/locations/us-west1/contextSets/my-context"
    )
    m_config = yaml.safe_load(model_config_yaml)

    assert gen.DEFAULT_EXECS_PER_MINUTE == 30
    assert gen.DEFAULT_SQLGEN_RUNNERS == 5
    assert m_config == {
        "generator": "query_data_api",
        "project_id": "test-project",
        "location": "us-west1",
        "use_rest_api": True,
        "execs_per_minute": 30,
        "context": {
            "datasource_references": {
                "cloud_sql_reference": {
                    "database_reference": {
                        "engine": "POSTGRESQL",
                        "project_id": "test-project",
                        "region": "us-west1",
                        "instance_id": "test-instance",
                        "database_id": "test-db",
                    },
                    "agent_context_reference": {
                        "context_set_id": "projects/test-project/locations/us-west1/contextSets/my-context"
                    },
                }
            }
        },
    }


def test_generate_db_config_no_credentials():
    params = {
        "project": "test-project",
        "region": "us-west1",
        "instance": "test-instance",
        "database": "test-db",
    }
    gen = PostgresConfigGenerator(params)
    db_config_yaml = gen.generate_db_config()

    config = yaml.safe_load(db_config_yaml)
    assert config == {
        "db_type": "postgres",
        "dialect": "postgres",
        "database_name": "test-db",
        "database_path": "test-project:us-west1:test-instance",
        "max_executions_per_minute": 180,
    }
    assert "user_name" not in config
    assert "password" not in config


def test_generate_model_config_with_table_ids(mock_params):
    mock_params["tables"] = ["public.accounts", "public.transactions"]
    gen = PostgresConfigGenerator(mock_params)
    m_config = yaml.safe_load(gen.generate_model_config("ctx"))
    db_ref = m_config["context"]["datasource_references"]["cloud_sql_reference"][
        "database_reference"
    ]
    assert db_ref["table_ids"] == ["public.accounts", "public.transactions"]
