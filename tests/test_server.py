from __future__ import annotations

import anyio

from coderag_mcp.server import SERVER_INSTRUCTIONS, build_mcp


class StubService:
    def self_check(self):
        return None


def test_build_mcp_sets_cli_operator_instructions():
    mcp = build_mcp(StubService())
    assert mcp.instructions == SERVER_INSTRUCTIONS
    assert "coderag-mcp --help" in mcp.instructions


def test_build_mcp_removes_stats_tool_and_resource():
    async def run():
        mcp = build_mcp(StubService())
        tools = await mcp._local_provider.list_tools()
        resources = await mcp._local_provider.list_resources()
        assert "catalog_stats" not in {tool.name for tool in tools}
        assert "coderag://stats" not in {str(resource.uri) for resource in resources}

    anyio.run(run)
