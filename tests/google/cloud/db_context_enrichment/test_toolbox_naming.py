import json
import re
from pathlib import Path

import yaml

# Model APIs enforce a 64-character limit on MCP tool names. Clients that prefix
# plugin tools as `mcp__plugin_<plugin>_<server>__<tool>` (e.g. Claude Code with
# plugin `db-context-engineering` and server `toolbox`) consume 44 characters for
# the prefix, leaving 20 characters for `<source>-<suffix>`.
MCP_TOOL_NAME_MAX_LENGTH = 64
MCP_PLUGIN_NAME = "db-context-engineering"
MCP_TOOLBOX_SERVER_NAME = "toolbox"
MCP_TOOLBOX_PREFIX = f"mcp__plugin_{MCP_PLUGIN_NAME}_{MCP_TOOLBOX_SERVER_NAME}__"
MCP_TOOLBOX_TOOL_MAX_LENGTH = MCP_TOOL_NAME_MAX_LENGTH - len(MCP_TOOLBOX_PREFIX)

REPO_ROOT = Path(__file__).resolve().parents[4]
PLUGIN_DIR = REPO_ROOT / "plugin"
INIT_REFS_DIR = PLUGIN_DIR / "skills" / "context-engineering-init" / "references"

EXPECTED_INIT_ENGINE_REFS = {
    "alloydb-postgres.md",
    "bigquery.md",
    "cloud-bigtable.md",
    "cloud-sql-mysql.md",
    "cloud-sql-postgres.md",
    "custom-engine.md",
    "firestore.md",
    "spanner-googlesql.md",
    "spanner-postgresql.md",
}


def _extract_yaml_blocks(markdown_text: str) -> list[str]:
    return re.findall(r"```yaml\s*\n(.*?)```", markdown_text, flags=re.DOTALL)


def test_plugin_manifest_prefix_math():
    """Verify prefix length math matches the published plugin manifests on disk."""
    plugin_json = json.loads((PLUGIN_DIR / "plugin.json").read_text(encoding="utf-8"))
    claude_plugin_json = json.loads(
        (PLUGIN_DIR / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8")
    )
    mcp_json = json.loads((PLUGIN_DIR / "mcp.json").read_text(encoding="utf-8"))
    mcp_config_json = json.loads(
        (PLUGIN_DIR / "mcp_config.json").read_text(encoding="utf-8")
    )

    assert plugin_json["name"] == MCP_PLUGIN_NAME
    assert claude_plugin_json["name"] == MCP_PLUGIN_NAME
    assert MCP_TOOLBOX_SERVER_NAME in claude_plugin_json["mcpServers"]
    assert MCP_TOOLBOX_SERVER_NAME in mcp_json["mcpServers"]
    assert MCP_TOOLBOX_SERVER_NAME in mcp_config_json["mcpServers"]

    # mcp__plugin_ (12) + db-context-engineering (22) + _ (1) + toolbox (7) + __ (2) = 44
    assert MCP_TOOLBOX_PREFIX == "mcp__plugin_db-context-engineering_toolbox__"
    assert len(MCP_TOOLBOX_PREFIX) == 44
    assert MCP_TOOL_NAME_MAX_LENGTH == 64
    assert MCP_TOOLBOX_TOOL_MAX_LENGTH == 20


def test_init_reference_templates_fit_mcp_tool_name_limit():
    """Ensure every engine template in context-engineering-init/references/ stays <= 64 chars."""
    engine_files = sorted(
        path
        for path in INIT_REFS_DIR.glob("*.md")
        if any(
            "kind: source" in block
            for block in _extract_yaml_blocks(path.read_text(encoding="utf-8"))
        )
    )
    assert EXPECTED_INIT_ENGINE_REFS <= {path.name for path in engine_files}

    example_name_re = re.compile(r"Data Source Name\s*\(e\.g\.,\s*`([^`]+)`")

    for ref_file in engine_files:
        text = ref_file.read_text(encoding="utf-8")
        yaml_blocks = _extract_yaml_blocks(text)
        assert yaml_blocks, f"No YAML block found in {ref_file.name}"

        template_yaml = yaml_blocks[0]
        if "<data_source_name>" in template_yaml:
            match = example_name_re.search(text)
            assert match is not None, (
                f"Expected a Data Source Name example in {ref_file.name}"
            )
            example_source = match.group(1)
            rendered_yaml = template_yaml.replace("<data_source_name>", example_source)
        else:
            rendered_yaml = template_yaml

        docs = [
            doc for doc in yaml.safe_load_all(rendered_yaml) if isinstance(doc, dict)
        ]
        sources = [doc for doc in docs if doc.get("kind") == "source"]
        tools = [doc for doc in docs if doc.get("kind") == "tool"]

        assert len(sources) == 1, f"Expected 1 source block in {ref_file.name}"
        assert tools, f"Expected tool blocks in {ref_file.name}"

        source_name = str(sources[0]["name"])
        for tool in tools:
            tool_name = str(tool["name"])
            assert tool.get("source") == source_name, (
                f"{ref_file.name}: tool '{tool_name}' source mismatch"
            )
            assert len(tool_name) <= MCP_TOOLBOX_TOOL_MAX_LENGTH, (
                f"{ref_file.name}: tool '{tool_name}' length ({len(tool_name)} chars) "
                f"exceeds max {MCP_TOOLBOX_TOOL_MAX_LENGTH} chars "
                f"(prefixed '{MCP_TOOLBOX_PREFIX}{tool_name}' is "
                f"{len(MCP_TOOLBOX_PREFIX) + len(tool_name)} > {MCP_TOOL_NAME_MAX_LENGTH} chars)"
            )
