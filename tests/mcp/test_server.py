import json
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
                "aura_analyze",
                "aura_search",
                "aura_read",
                "aura_health",
                "aura_crew_read",
                "aura_context",
                "aura_expand",
                "aura_status",
            }
            assert "steps" in str(
                await client.read_resource("aura://analysis/workflow")
            )
            expand = next(t for t in tools if t.name == "aura_expand")
            assert set(expand.inputSchema["properties"]) == {
                "path",
                "offset",
                "limit",
                "target",
            }
            scoped = await client.call_tool("aura_expand", {"path": "wiki/Harbor.md"})
            assert len(scoped.content) == 1
            assert json.loads(scoped.content[0].text)["source"] == "wiki/Harbor.md"
            for t in tools:
                if t.name == "aura_analyze":
                    result = await client.call_tool(
                        t.name,
                        {"skill": "workflow", "payload": {"steps": [{"id": "export"}]}},
                    )
                    assert (
                        not result.isError
                        and result.structuredContent["stop_at"] == "export"
                    )
                    continue
                args = {
                    "aura_search": {"query": "Harbor palette"},
                    "aura_read": {"path": "wiki/Harbor.md"},
                }.get(t.name, {})
                result = await client.call_tool(t.name, args)
                assert not result.isError and result.content
                if t.name == "aura_expand":
                    edges = [json.loads(c.text) for c in result.content]
                    assert any(
                        e["source"] == "wiki/Harbor.md"
                        and e["target"] == "projects/Proof.md"
                        for e in edges
                    )
                if t.name == "aura_status":
                    assert json.loads(result.content[0].text)["writes"] is False
                if t.name == "aura_health":
                    assert json.loads(result.content[0].text)["notes"] == 3
                    assert json.loads(result.content[0].text)["skipped"] == {
                        "restricted": 2
                    }
                if args:
                    assert "sea green" in str(result.content)
            assert "Unavailable" in str(
                await client.call_tool("aura_read", {"path": "wiki/Private.md"})
            )
            assert "crew" in str(await client.read_resource("aura://skills"))
            assert "Peer Review" in str(
                await client.get_prompt("workflow", {"skill": "crew"})
            )


@pytest.mark.asyncio
async def test_stdio_isolates_bad_notes_and_reports_only_counts(lab):
    header = b"---\nstatus: approved\nprivate: false\n"
    (lab / "wiki/Secret.md").write_bytes(header + b"private: false\n---\nHidden")
    (lab / "wiki/Malformed.md").write_bytes(header + b"date: 2026-02-30\n---\nHidden")
    (lab / "wiki/Binary.md").write_bytes(b"\xff")
    (lab / "wiki/Integer.md").write_bytes(header + b"x: !!int ''\n---\nHidden")
    (lab / "wiki/Boolean.md").write_bytes(
        b"---\nstatus: approved\nprivate: !!bool perhaps\n---\nHidden"
    )
    (lab / "wiki/Time.md").write_bytes(header + b"x: !!timestamp soon\n---\nHidden")
    (lab / "wiki/Case.md").write_bytes(header + b"Private: true\n---\nHidden")
    (lab / "projects/Good.md").write_bytes(header + b"---\nFound [[Good]]")
    (lab / "board/Requests.md").write_bytes(
        header + b"---\n## For Mira from Owen\n  - [ ] Found\n## For Owen\n- [ ] Other"
    )
    child = """
import sys
from pathlib import Path
from aura_mind.core import privacy
from aura_mind.mcp.server import main
privacy.LAB = Path(sys.argv.pop(1))
main()
"""
    params = StdioServerParameters(command=sys.executable, args=["-c", child, str(lab)])
    async with stdio_client(params) as (reader, writer):
        async with ClientSession(reader, writer) as client:
            await client.initialize()
            assigned = await client.call_tool("aura_crew_read", {"receiver": "Mira"})
            assert not assigned.isError
            assert "Found" in str(assigned.content) and "Other" not in str(
                assigned.content
            )
            focused = await client.call_tool("aura_context", {"project": "Unrelated"})
            assert not focused.isError
            assert "Good.md" not in str(focused.content)
            assert "Found" not in str(focused.content)
            for name in (
                "aura_search",
                "aura_context",
                "aura_crew_read",
                "aura_expand",
                "aura_health",
            ):
                args = {"query": "Found Hidden"} if name == "aura_search" else {}
                result = await client.call_tool(name, args)
                assert not result.isError
                assert all(
                    word not in str(result)
                    for word in ("Secret", "Malformed", "Binary", "Hidden")
                )
                if name == "aura_health":
                    assert json.loads(result.content[0].text)["notes"] == 2
                    assert json.loads(result.content[0].text)["skipped"] == {
                        "invalid_metadata": 6,
                        "invalid_encoding": 1,
                    }
                elif name == "aura_expand":
                    assert "Good.md" in str(result.content)
                else:
                    assert "Found" in str(result.content)
