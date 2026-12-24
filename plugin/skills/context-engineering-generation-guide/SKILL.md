---
name: context-engineering-generation-guide
description: Guidelines and best practices for generating context items (Templates, Facets, Value Searches). Use this skill whenever the user asks to create, author, or generate context for database enrichment, or asks for examples and instructions on how to write templates, facets, or value searches. It helps bridge the gap between LLMs and structured databases. For running the automated generation, evaluation, and tuning lifecycle, see the context-engineering-workflow skill.
---

# Skill: Context Generation Guide

> **Note**: This skill covers manual authoring standards and syntax rules for individual context items. If the user asks to **optimize, tune, evaluate, or run the end-to-end workflow** for a database or project (e.g., from a design doc or database schema), use the [context-engineering-workflow](../context-engineering-workflow/SKILL.md) skill instead.

This skill provides the agent with the necessary information, concepts, and best practices to generate high-quality context items for the "Context Engineering Agent". This context bridges the gap between LLMs and structured databases, enabling accurate Natural Language to SQL and GQL generation.

## Overview

Context generation allows you to create specific, high-value items in three forms:

1.  **Templates**: End-to-end mappings linking a natural language query to a complete, runnable SQL or GQL query. They teach the system overarching operational logic, table join infrastructures, and graph traversal rules.
2.  **Facets**: Reusable, modular SQL/GQL fragments (like a `WHERE` clause, specialized join, or graph `MATCH` pattern). They are dynamically injected filters linked to specific vocabulary or terminology.
3.  **Value Searches**: Specialized queries used when a value in the natural language query does not perfectly match the stored value in the database. They employ mapping functions to find candidate values across relational and graph property tables.

## Workflow

When asked to generate context items:
1.  **Identify the Type**: Determine if the user wants to create a Template, Facet, or Value Search.
2.  **Gather Information**: Ensure you have all the required information for the chosen context type as described in the "Context Type Definitions" section below. If information is missing, try to explore the database to find it or ask the user for clarification.
3.  **Select Dialect Reference**: Identify the target database dialect (PostgreSQL, Spanner GoogleSQL, Spanner PostgreSQL, BigQuery GoogleSQL, MySQL, Bigtable, or Firestore) and consult the corresponding file in `references/` for specific syntax and patterns.
4.  **Parameterize**: Follow the [Phrase Extraction and Parameterization Guidelines](references/phrase_extraction/guidelines.md) to generalize the values.
5.  **Format Output**: Construct the final JSON object according to the examples in the reference files.
6.  **Validate Value Searches**: If generating Value Searches, validate each `query` against the database engine when database query execution is available (see [Value Search Validation](#value-search-validation)).
7.  **Save Context**: Use the appropriate MCP tool (e.g., `mutate_context_set`) to save or update the context set.
8.  **Validate**: Call `validate_context_set` on the file you just modified. If invalid, fix each issue via `mutate_context_set` and re-validate until clean. Stop after two failed attempts and surface remaining issues to the user.

Note: Use the `mutate_context_set` tool for all ContextSet changes. It supports granular additions, updates, and deletions of ContextSet items without replacing the whole file. Pass mutation payloads directly — the tool handles all file I/O internally, so the agent should not read the target file beforehand.

## Context Type Definitions & Rationale

A `ContextSet` is the central artifact managed by the Context Engineering Agent, containing structured knowledge to help the Gemini Data Analytics API understand your database and business logic. 

The following are the currently supported context types:

---

## 1. Blueprints for Predictable SQL Generation: Templates & Facets

**Templates** and **Facets** act as structural **blueprints** that use the pattern of ML tool selection and tool calling to constrain SQL generation. By providing the model with these pre-defined patterns, you ensure that generated queries are highly predictable, structurally sound, and adhere to established database join structures.

### Templates
* **Purpose**: A blueprint for a complete query lifecycle. It maps a representative natural language query to an executable SQL statement and a declarative intent, teaching the model the overarching operational logic and join paths for a common query pattern.
* **Parameterization**: Templates are generalized by replacing literal values in the SQL and intent with placeholders (`$1`, `$2` for PostgreSQL / AlloyDB / Spanner PostgreSQL / Cloud Bigtable BTQL / Firestore MQL, or `?` in both `parameterized_sql` and `parameterized_intent` for Spanner GoogleSQL, BigQuery GoogleSQL, and MySQL — see [Phrase Extraction and Parameterization Guidelines](references/phrase_extraction/guidelines.md)) to match query variations.
* **Schema Layout**:
```json
{
  "templates": [
    {
      "nl_query": "How many accounts are in London?",
      "sql": "SELECT count(*) FROM account WHERE account.city = 'London'",
      "intent": "How many accounts are in London?",
      "manifest": "How many accounts are in a given city?",
      "parameterized": {
        "parameterized_sql": "SELECT count(*) FROM account WHERE account.city = $1",
        "parameterized_intent": "How many accounts are in $1?"
      }
    }
  ]
}
```

### Facets
* **Purpose**: A modular blueprint fragment representing a specific condition, filter, or specialized join predicate. They are dynamically injected filters linked to specific vocabulary, allowing the model to compose complex queries from smaller, validated fragments.
* **Qualification Rule**: To prevent syntax and ambiguity errors during multi-table joins, **every column reference in a facet MUST be qualified with its table name** (e.g., `table_name.column_name`).
* **Schema Layout**:
```json
{
  "facets": [
    {
      "sql_snippet": "products.rating > 4.5",
      "intent": "highly rated products (above 4.5)",
      "manifest": "highly rated products (above a given number)",
      "parameterized": {
        "parameterized_sql_snippet": "products.rating > $1",
        "parameterized_intent": "highly rated products (above $1)"
      }
    }
  ]
}
```

---

## 2. Resolving the Value Linking Problem: Value Search Queries

When executing blueprint-driven SQL generation, the model inevitably runs into the **value linking problem**—where values in a user's natural language query (e.g., "Heathrow", "Lndn", "active") do not match the exact spelling, case, or formatting of stored records in the database (e.g., "London Heathrow", "London", "ACTIVE_STATUS"). 

**Value Search Queries** are the developer-defined mechanism used to resolve the value linking problem, mapping user-supplied terms to their precise schema locations and database records using exact, trigram, or semantic match functions.

* **Schema Layout**:
```json
{
  "value_searches": [
    {
      "query": "SELECT T.\"name\" AS value, 'airports.name' AS columns, 'Airport Name' AS concept_type, (T.\"name\" <-> $value::text) AS distance, '{}'::text AS context FROM \"airports\" T WHERE T.\"name\" % $value::text",
      "concept_type": "Airport Name",
       "description": "Fuzzy match using standard trigram for partial airport names"
    }
  ]
}
```

### Value Search Validation

After generating candidate Value Search queries, when database query execution is available, validate each query against the database engine before saving:

1. **Prepare Query**: Replace `$value` (or `@value`) with a realistic sample literal and prepare the query for validation as specified in the corresponding dialect reference — or, if unspecified, to verify it compiles without scanning the full dataset (e.g., via dry-run, plan mode, or a minimal valid result limit).
2. **Execute**: Run the validation query against the database.
3. **Handle Results**:
   - **Success (Execution Plan or Valid Result)**: The query is verified valid on the engine. Proceed to save via `mutate_context_set`.
   - **Schema or Syntax Error**: Inspect the database schema to verify table/graph, column/property names, and casing, correct identifier quoting (e.g., `T."col"`), and re-validate. Stop after 2 failed attempts and surface remaining issues to the user.
   - **Missing Extension, Index, or Function**: If a required extension (e.g., `pg_trgm`, `vector`), index (e.g., `FULLTEXT`), or search function is missing:
     - In interactive runs, prompt the user with the required setup command from the dialect reference (e.g., `CREATE EXTENSION IF NOT EXISTS pg_trgm;`) and ask whether they will apply it, switch to a simpler supported template (e.g., `EXACT_MATCH_STRINGS`), or drop the value search. In autonomous runs, switch to a simpler supported template or drop it without pausing.
     - If the prerequisite is not applied, report the missing requirement in your final response.

## Best Practices

### General
*   **Focus on Quality**: Provide accurate and representative examples.
*   **Avoid Redundancy**: Don't create duplicate templates or facets for the same logic.

### Templates & Facets
*   Ensure SQL is valid for the target dialect.
*   Intents should be clear and descriptive.
*   **Use Parameters**: parameterize values in the SQL and intent according to the [Phrase Extraction and Parameterization Guidelines](references/phrase_extraction/guidelines.md). This is necessary to generalize the context items so they can match variations of user queries.

### Facets
*   **Always qualify every column reference with its table name** (`table.column`) in both the literal and parameterized SQL snippets. A facet is injected into a larger query that may join multiple tables, so unqualified column names risk ambiguity errors or silently binding to the wrong column. Do not use aliases — the surrounding query controls them.

### Value Searches
*   Choose the appropriate match function based on the column content and performance requirements.
*   **Cloud Bigtable (BTQL) single-entry limit**: Include **at most 1 `value_searches` entry** per `ContextSet` for Bigtable. `GDAToolService` combines multiple `value_searches` entries into a single query using `UNION ALL` (`SetOperationScan`), which fails on BTQL (`BTQL Version does not support SetOperationScan`); see [Bigtable Value Search](references/value_search/bigtable.md).
*   **Embeddings**: In interactive runs, if pre-computed embedding columns (e.g., `vector`, `ARRAY<FLOAT64>`, `varbinary`) exist in the schema, for each populated column ask the user which embedding model ID was used (and the target text column if not obvious) without recommending options for these factual questions; for each `NULL` embedding column, ask how to handle it (e.g., populate it, switch templates, use inline embeddings if supported by the dialect, or drop it, with a recommended option), and wait for their response before proceeding.
*   **Index Recommendations**: If any fuzzy or semantic search column lacks its recommended index, output a `### Recommended Indexes` section in your final response with the `CREATE INDEX` statements from the dialect reference.

## Shared Guidelines

*   [Phrase Extraction and Parameterization](references/phrase_extraction/guidelines.md): Instructions for extracting value phrases and replacing them with placeholders.

## Dialect References

For specific SQL/NoSQL templates, examples, and performance recommendations, refer to the subdirectories in `references/`:

*   **Templates**:
    *   [PostgreSQL](references/template/postgresql.md)
    *   [Spanner GoogleSQL](references/template/googlesql.md)
    *   [Spanner PostgreSQL](references/template/spanner-postgresql.md)
    *   [BigQuery GoogleSQL](references/template/bigquery.md)
    *   [MySQL](references/template/mysql.md)
    *   [Bigtable](references/template/bigtable.md)
    *   [Firestore (MQL)](references/template/firestore.md)
*   **Facets**:
    *   [PostgreSQL](references/facet/postgresql.md)
    *   [Spanner GoogleSQL](references/facet/googlesql.md)
    *   [Spanner PostgreSQL](references/facet/spanner-postgresql.md)
    *   [BigQuery GoogleSQL](references/facet/bigquery.md)
    *   [MySQL](references/facet/mysql.md)
    *   [Bigtable](references/facet/bigtable.md)
    *   [Firestore (MQL)](references/facet/firestore.md)
*   **Value Searches**:
    *   [PostgreSQL](references/value_search/postgresql.md)
    *   [Spanner GoogleSQL](references/value_search/googlesql.md)
    *   [Spanner PostgreSQL](references/value_search/spanner-postgresql.md)
    *   [BigQuery GoogleSQL](references/value_search/bigquery.md)
    *   [MySQL](references/value_search/mysql.md)
    *   [Bigtable](references/value_search/bigtable.md)
    *   [Firestore (MQL)](references/value_search/firestore.md)
