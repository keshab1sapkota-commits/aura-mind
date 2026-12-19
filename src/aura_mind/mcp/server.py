import argparse

from mcp.server.fastmcp import FastMCP

from ..cli.main import status
from ..core.vault import read
from ..engines.collaboration import requests
from ..engines.context import briefing
from ..engines.graph import graph
from ..engines.health import check
from ..engines.search import search
from ..services import catalog, guide
from ..team import AGENT_ACTIONS, Room

server = FastMCP(
    "Aura Mind Lab",
    instructions="Synthetic data only. Results are evidence candidates. No writes or real vault access.",
)


@server.tool()
def aura_search(query: str, limit: int = 5) -> list[dict]:
    """Find ranked lab passages with source locations."""
    return search(query, limit)


@server.tool()
def aura_read(path: str) -> str:
    """Read an approved synthetic note."""
    return read(path) or "Unavailable in lab"


for name, func, description in [
    ("aura_status", status, "Show current lab configuration"),
    ("aura_health", check, "Check simple lab links"),
    ("aura_context", briefing, "Get the project briefing"),
    ("aura_crew_read", requests, "List open board requests"),
    ("aura_expand", graph, "List lab note relationships"),
]:
    server.tool(name=name, description=description)(func)


@server.resource("aura://skills")
def skills() -> str:
    return ", ".join(catalog())


@server.prompt()
def workflow(skill: str) -> str:
    return guide(skill)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "--team", metavar="ROOM", help="Opt into a synthetic collaboration room"
    )
    args = parser.parse_args()
    if args.team is None:
        return server.run(transport="stdio")
    room = Room(args.team)
    workspace = FastMCP(
        "Aura Mind Team Lab",
        instructions="Fictional data only. Read the current revision before submitting. Only a human can review proposals outside MCP.",
    )
    for action in AGENT_ACTIONS:
        workspace.tool(name=f"team_{action}")(getattr(room, action))
    workspace.run(transport="stdio")
