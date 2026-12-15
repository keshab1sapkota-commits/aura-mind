import sys

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


@pytest.mark.asyncio
async def test_stdio():
    params = StdioServerParameters(
        command=sys.executable,
        args=["-c", "from aura_mind.mcp.server import main; main()"],
    )
    async with stdio_client(params) as (reader, writer):
        async with ClientSession(reader, writer) as client:
            await client.initialize()
            tools = (await client.list_tools()).tools
            assert {t.name for t in tools} == {
                "aura_search",
                "aura_read",
                "aura_health",
                "aura_crew_read",
                "aura_context",
                "aura_expand",
                "aura_status",
            }
            for t in tools:
                args = {
                    "aura_search": {"query": "Harbor palette"},
                    "aura_read": {"path": "wiki/Harbor.md"},
                }.get(t.name, {})
                result = await client.call_tool(t.name, args)
                assert not result.isError and result.content
                if args:
                    assert "sea green" in str(result.content)
            assert "Unavailable" in str(
                await client.call_tool("aura_read", {"path": "wiki/Private.md"})
            )
            assert "crew" in str(await client.read_resource("aura://skills"))
            assert "Peer Review" in str(
                await client.get_prompt("workflow", {"skill": "crew"})
            )
