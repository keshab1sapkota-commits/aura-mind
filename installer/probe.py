"""Verify the candidate server with the candidate environment before activation."""

import asyncio
import sys

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


async def check(command):
    async with stdio_client(StdioServerParameters(command=command)) as streams:
        async with ClientSession(*streams) as client:
            await client.initialize()
            tools = {item.name for item in (await client.list_tools()).tools}
            if not {"aura_search", "aura_read", "aura_health"} <= tools:
                raise RuntimeError("Missing lab tools")
            result = await client.call_tool("aura_search", {"query": "Harbor palette"})
            if result.isError or "wiki/Harbor.md" not in str(result.content):
                raise RuntimeError("Lab retrieval failed")


if __name__ == "__main__":
    asyncio.run(check(sys.argv[1]))
