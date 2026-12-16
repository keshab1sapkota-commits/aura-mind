import argparse
import json
import sys

from ..core.vault import read
from ..engines.collaboration import requests
from ..engines.context import briefing
from ..engines.evaluation import evaluate
from ..engines.graph import graph
from ..engines.health import check
from ..engines.memory import compare
from ..engines.search import search
from ..services import catalog, guide


def status():
    return {
        "vault": "synthetic lab",
        "writes": False,
        "skills": len(catalog()),
        "search": "local keyword",
        "mcp": "stdio",
    }


def main():
    # Windows pipes can default to a legacy code page even on a UTF-8 console.
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    commands = {
        "skills": catalog,
        "status": status,
        "doctor": check,
        "check": check,
        "briefing": briefing,
        "board": requests,
        "links": graph,
        "test": evaluate,
    }
    parser = argparse.ArgumentParser(description="Aura Mind · read-only lab")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in [*commands, *catalog()]:
        command = sub.add_parser(name)
        if name == "board":
            command.add_argument("--receiver")
        if name == "briefing":
            command.add_argument("--project")
    for name in ("search", "read"):
        sub.add_parser(name).add_argument("value")
    sub.add_parser("compare").add_argument("texts", nargs=2)
    args = parser.parse_args()
    cmd = args.command
    if cmd in catalog():
        print(guide(cmd))
        return
    if cmd == "search":
        result = search(args.value)
    elif cmd == "board":
        result = requests(args.receiver)
    elif cmd == "briefing":
        result = briefing(args.project)
    elif cmd == "read":
        result = read(args.value)
        if result is None:
            parser.error("Unavailable in lab")
    elif cmd == "compare":
        result = compare(*args.texts)
    else:
        result = commands[cmd]()
    print(json.dumps(result, indent=2, ensure_ascii=False))
    if cmd in ("check", "doctor") and not result["ok"]:
        return 1
    if cmd == "test" and not all(x["passed"] for x in result):
        return 1
