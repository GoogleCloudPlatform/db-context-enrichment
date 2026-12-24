import json
import os
import stat

import pytest
from fastmcp.exceptions import ToolError

from google.cloud.db_context_enrichment import main as mcp_main
from google.cloud.db_context_enrichment.dataset.dataset_generator import (
    generate_dataset,
)


@pytest.mark.asyncio
async def test_generate_dataset_success(tmp_path):
    output_file = tmp_path / "dataset.json"
    entries = [
        {
            "id": "1",
            "database": "db1",
            "nlq": "Get users",
            "golden_sql": "SELECT * FROM users",
        }
    ]
    result = await generate_dataset(json.dumps(entries), str(output_file))

    assert "Successfully saved dataset" in result
    assert os.path.exists(output_file)
    assert json.loads(output_file.read_text()) == entries


@pytest.mark.asyncio
async def test_generate_dataset_invalid_json(tmp_path):
    output_file = tmp_path / "dataset.json"
    result = await generate_dataset("invalid json", str(output_file))
    assert "Error saving dataset" in result


@pytest.mark.asyncio
async def test_generate_dataset_not_a_list(tmp_path):
    output_file = tmp_path / "dataset.json"
    result = await generate_dataset('{"id": "1"}', str(output_file))
    assert "Error saving dataset" in result
    assert "Dataset entries must be a list of objects" in result


@pytest.mark.asyncio
async def test_generate_dataset_missing_keys(tmp_path):
    output_file = tmp_path / "dataset.json"
    entries = [{"id": "1", "database": "db1"}]
    result = await generate_dataset(json.dumps(entries), str(output_file))
    assert "Error saving dataset" in result
    assert "missing required keys" in result


@pytest.mark.asyncio
async def test_generate_dataset_refuses_silent_overwrite(tmp_path):
    output_file = tmp_path / "dataset.json"
    seed = [
        {"id": "1", "database": "db1", "nlq": "Q1", "golden_sql": "SELECT 1"},
        {"id": "2", "database": "db1", "nlq": "Q2", "golden_sql": "SELECT 2"},
    ]
    await generate_dataset(json.dumps(seed), str(output_file))

    incoming = [{"id": "3", "database": "db1", "nlq": "Q3", "golden_sql": "SELECT 3"}]
    result = await generate_dataset(json.dumps(incoming), str(output_file))
    assert "Refusing to silently overwrite" in result
    assert json.loads(output_file.read_text()) == seed

    # MCP tool wrapper raises ToolError (isError=True) on refusal.
    with pytest.raises(ToolError, match="Refusing to silently overwrite"):
        await mcp_main.generate_dataset(json.dumps(incoming), str(output_file))


@pytest.mark.asyncio
async def test_generate_dataset_allows_writing_over_empty_list_or_whitespace(tmp_path):
    for content in ("[]", "   \n"):
        f = tmp_path / "empty.json"
        f.write_text(content, encoding="utf-8")
        incoming = [
            {"id": "1", "database": "db1", "nlq": "Q1", "golden_sql": "SELECT 1"}
        ]
        result = await generate_dataset(json.dumps(incoming), str(f))
        assert "Successfully saved dataset" in result
        assert json.loads(f.read_text()) == incoming


@pytest.mark.asyncio
async def test_generate_dataset_merge_appends_and_updates(tmp_path):
    output_file = tmp_path / "dataset.json"
    seed = [
        {"id": "1", "database": "db1", "nlq": "Q1", "golden_sql": "SELECT 1"},
        {"id": "2", "database": "db1", "nlq": "Q2", "golden_sql": "SELECT 2"},
    ]
    await generate_dataset(json.dumps(seed), str(output_file))

    batch = [
        {"id": "2", "database": "db1", "nlq": "Q2 updated", "golden_sql": "SELECT 22"},
        {"id": "3", "database": "db1", "nlq": "Q3", "golden_sql": "SELECT 3"},
    ]
    result = await generate_dataset(json.dumps(batch), str(output_file), merge=True)
    assert "Successfully merged dataset" in result
    assert "existing=2, added=1, updated=1, total=3" in result
    merged = json.loads(output_file.read_text())
    assert [e["id"] for e in merged] == ["1", "2", "3"]
    assert merged[1]["nlq"] == "Q2 updated"


@pytest.mark.asyncio
async def test_generate_dataset_merge_rejects_existing_duplicates_and_invalid(tmp_path):
    dup_file = tmp_path / "dup.json"
    dup_file.write_text(
        json.dumps(
            [
                {
                    "id": "1",
                    "database": "db1",
                    "nlq": "Old 1a",
                    "golden_sql": "SELECT 1",
                },
                {
                    "id": "1",
                    "database": "db1",
                    "nlq": "Old 1b",
                    "golden_sql": "SELECT 11",
                },
            ]
        ),
        encoding="utf-8",
    )
    incoming = [
        {"id": "2", "database": "db1", "nlq": "New 2", "golden_sql": "SELECT 2"}
    ]
    res_dup = await generate_dataset(json.dumps(incoming), str(dup_file), merge=True)
    assert "Duplicate dataset entry id" in res_dup
    # Original file is untouched (no silent data loss).
    assert len(json.loads(dup_file.read_text())) == 2

    bad_file = tmp_path / "bad.json"
    bad_file.write_text(
        json.dumps([{"id": "99", "nlq": "Missing sql"}]), encoding="utf-8"
    )
    res_bad = await generate_dataset(json.dumps(incoming), str(bad_file), merge=True)
    assert "Error saving dataset" in res_bad


@pytest.mark.asyncio
async def test_generate_dataset_explicit_overwrite(tmp_path):
    output_file = tmp_path / "dataset.json"
    seed = [{"id": "1", "database": "db1", "nlq": "Seed", "golden_sql": "SELECT 1"}]
    await generate_dataset(json.dumps(seed), str(output_file))

    replacement = [
        {"id": "9", "database": "db1", "nlq": "Replaced", "golden_sql": "SELECT 9"}
    ]
    result = await generate_dataset(
        json.dumps(replacement), str(output_file), overwrite=True
    )
    assert "overwrote 1 existing entries with 1 entries" in result
    assert json.loads(output_file.read_text()) == replacement


@pytest.mark.asyncio
async def test_generate_dataset_preserves_permissions_and_symlinks(tmp_path):
    real_file = tmp_path / "real_dataset.json"
    link_file = tmp_path / "link_dataset.json"
    real_file.write_text("[]", encoding="utf-8")
    os.chmod(real_file, 0o644)
    os.symlink(real_file, link_file)

    entries = [{"id": "1", "database": "db1", "nlq": "Q", "golden_sql": "SELECT 1"}]
    result = await generate_dataset(json.dumps(entries), str(link_file))
    assert "Successfully saved dataset" in result
    assert link_file.is_symlink()
    assert stat.S_IMODE(os.stat(real_file).st_mode) == 0o644
    assert json.loads(real_file.read_text()) == entries


@pytest.mark.asyncio
async def test_generate_dataset_rejects_invalid_ids_and_conflicting_flags(tmp_path):
    output_file = tmp_path / "dataset.json"
    for bad_id in (None, "", "   ", True, {"a": 1}):
        res = await generate_dataset(
            json.dumps(
                [
                    {
                        "id": bad_id,
                        "database": "db1",
                        "nlq": "Q",
                        "golden_sql": "SELECT 1",
                    }
                ]
            ),
            str(output_file),
        )
        assert "Error saving dataset" in res

    res_flags = await generate_dataset(
        json.dumps(
            [{"id": "1", "database": "db1", "nlq": "Q", "golden_sql": "SELECT 1"}]
        ),
        str(output_file),
        overwrite=True,
        merge=True,
    )
    assert "Cannot specify both overwrite=True and merge=True" in res_flags


@pytest.mark.asyncio
async def test_overwrite_recovers_non_utf8_file_and_bom_merges(tmp_path):
    bad_file = tmp_path / "corrupt.json"
    bad_file.write_bytes(b"\xff\xfe\x00\x00not-utf8")

    # Refused without overwrite=True
    refused = await generate_dataset(
        json.dumps(
            [{"id": "1", "database": "db", "nlq": "q1", "golden_sql": "SELECT 1"}]
        ),
        str(bad_file),
    )
    assert refused.startswith("Error saving dataset:")

    # Replaced cleanly with overwrite=True
    ok = await generate_dataset(
        json.dumps(
            [{"id": "1", "database": "db", "nlq": "q1", "golden_sql": "SELECT 1"}]
        ),
        str(bad_file),
        overwrite=True,
    )
    assert ok.startswith("Successfully saved dataset")
    assert json.loads(bad_file.read_text(encoding="utf-8"))[0]["id"] == "1"

    # UTF-8 BOM file merges cleanly
    bom_file = tmp_path / "bom.json"
    bom_file.write_bytes(
        b"\xef\xbb\xbf"
        + json.dumps(
            [{"id": "a", "database": "db", "nlq": "qa", "golden_sql": "SELECT 1"}]
        ).encode("utf-8")
    )
    merged = await generate_dataset(
        json.dumps(
            [{"id": "b", "database": "db", "nlq": "qb", "golden_sql": "SELECT 2"}]
        ),
        str(bom_file),
        merge=True,
    )
    assert merged.startswith("Successfully merged dataset")
    assert [e["id"] for e in json.loads(bom_file.read_text(encoding="utf-8"))] == [
        "a",
        "b",
    ]
