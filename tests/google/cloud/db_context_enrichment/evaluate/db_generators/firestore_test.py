import pytest
import yaml

from google.cloud.db_context_enrichment.evaluate.db_generators.firestore import (
    FirestoreConfigGenerator,
)


@pytest.fixture
def mock_params():
    return {
        "project": "cloud-db-nl2sql",
        "database": "nl2sql-mflix",
        "endpoint": "test-firestore.sandbox.googleapis.com",
    }


def test_generate_db_config(mock_params):
    gen = FirestoreConfigGenerator(mock_params)
    db_config_yaml = gen.generate_db_config()

    assert gen.DIALECT == "mongodb"

    config = yaml.safe_load(db_config_yaml)
    assert config == {
        "db_type": "mongodb",
        "dialect": "mongodb",
        "database_name": "nl2sql-mflix",
        "database_path": "",
        "firestore_database": "projects/cloud-db-nl2sql/databases/nl2sql-mflix",
        "max_executions_per_minute": 120,
    }


def test_generate_model_config(mock_params):
    mock_params_with_cols = {
        **mock_params,
        "collection_ids": ["orders", "products", "customers"],
        "region": "us-central1",
    }
    gen = FirestoreConfigGenerator(mock_params_with_cols)
    model_config_yaml = gen.generate_model_config(
        "projects/cloud-db-nl2sql/locations/us-central1/contextSets/mflix-context"
    )
    m_config = yaml.safe_load(model_config_yaml)

    assert gen.DEFAULT_EXECS_PER_MINUTE == 30
    assert gen.DEFAULT_SQLGEN_RUNNERS == 5
    assert m_config == {
        "generator": "query_data_api",
        "project_id": "cloud-db-nl2sql",
        "location": "us-central1",
        "use_rest_api": True,
        "execs_per_minute": 30,
        "context": {
            "datasource_references": {
                "firestore_reference": {
                    "database_reference": {
                        "project_id": "cloud-db-nl2sql",
                        "database_id": "nl2sql-mflix",
                        "collection_ids": [
                            "orders",
                            "products",
                            "customers",
                        ],
                    },
                    "agent_context_reference": {
                        "context_set_id": "projects/cloud-db-nl2sql/locations/us-central1/contextSets/mflix-context"
                    },
                }
            }
        },
    }


def test_generate_model_config_no_collections(mock_params):
    gen = FirestoreConfigGenerator(mock_params)
    model_config_yaml = gen.generate_model_config(
        "projects/cloud-db-nl2sql/locations/us-central1/contextSets/mflix-context"
    )
    m_config = yaml.safe_load(model_config_yaml)

    assert m_config == {
        "generator": "query_data_api",
        "project_id": "cloud-db-nl2sql",
        "location": "global",
        "use_rest_api": True,
        "execs_per_minute": 30,
        "context": {
            "datasource_references": {
                "firestore_reference": {
                    "database_reference": {
                        "project_id": "cloud-db-nl2sql",
                        "database_id": "nl2sql-mflix",
                    },
                    "agent_context_reference": {
                        "context_set_id": "projects/cloud-db-nl2sql/locations/us-central1/contextSets/mflix-context"
                    },
                }
            }
        },
    }


def test_firestore_missing_database_raises():
    with pytest.raises(
        ValueError,
        match="Missing required fields in tools.yaml config for 'firestore': database",
    ):
        FirestoreConfigGenerator({"project": "my-project"})


def test_firestore_accepts_tables_key_from_state_md(mock_params):
    gen = FirestoreConfigGenerator({**mock_params, "tables": ["movies", "users"]})
    ref = gen.build_datasource_reference("ctx-1")
    assert ref["firestore_reference"]["database_reference"]["collection_ids"] == [
        "movies",
        "users",
    ]
