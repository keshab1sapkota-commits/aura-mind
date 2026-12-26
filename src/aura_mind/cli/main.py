import argparse
import json
import sqlite3
import sys

from ..core import privacy
from ..core.config import add_workspace_options, select_workspace
from ..core.vault import PAGE_CHARS, read_window
from ..engines.analysis import HELPERS, analyze
from ..engines.collaboration import requests
from ..engines.context import briefing
from ..engines.evaluation import evaluate
from ..engines.graph import graph
from ..engines.health import check
from ..engines.memory import compare
from ..engines.search import search
from ..history import History
from ..services import catalog, guide
from ..team import AGENT_ACTIONS, Room


def _team(args):
    room = Room(args.room, actor="operator", channel="cli")
    if args.action == "audit":
        return room.audit()
    if args.action == "checkpoint":
        return room.checkpoint(args.label)
    if args.action == "restore":
        return room.restore(args.label, args.destination)
    if args.action == "pending":
        return room.pending()
    if args.action == "review":
        if not sys.stdin.isatty() or not sys.stdout.isatty():
            raise PermissionError("Use an interactive terminal for review")
        view = room.review(args.number)
        print(json.dumps(view, indent=2))
        decision = input(
            f"Type approve {args.number} or reject {args.number} to confirm, or Enter to cancel. "
        )
        if not decision:
            return {"event": "cancelled"}
        return room.decide(args.number, view["digest"], decision)
    if args.action == "snapshot":
        return room.snapshot(args.receiver, args.budget)
    if args.action == "search":
        return room.search(
            args.query, args.limit, args.offset, args.history, args.across_scopes
        )
    if hasattr(sys.stdin, "reconfigure"):
        sys.stdin.reconfigure(encoding="utf-8-sig")
    data = json.load(sys.stdin)
    if not isinstance(data, dict):
        raise ValueError("Supply a JSON object on standard input")
    return getattr(room, args.action)(**data)


def status():
    return {
        "vault": "explicit synthetic vault"
        if privacy.active_profile()
        else "synthetic lab",
        "writes": False,
        "skills": len(catalog()),
        "search": "local keyword + QMD snapshot"
        if privacy.active_profile() and privacy.active_profile().index
        else "local keyword",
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
    parser = argparse.ArgumentParser(description="Aura Mind · synthetic lab")
    sub = parser.add_subparsers(dest="command", required=True)
    for name in [*commands, *catalog()]:
        command = sub.add_parser(name)
        if name == "links":
            command.add_argument("--path")
            command.add_argument("--target")
        if name == "board":
            command.add_argument("--receiver")
        if name == "briefing":
            command.add_argument("--project")
    lookup = sub.add_parser("search")
    lookup.add_argument("value")
    lookup.add_argument("--project")
    reader = sub.add_parser("read")
    reader.add_argument("value")
    reader.add_argument(
        "--offset", type=int, default=0, help="Character offset, negative for tail"
    )
    reader.add_argument("--limit", type=int, default=PAGE_CHARS)
    sub.add_parser("compare").add_argument("texts", nargs=2)
    analysis = sub.add_parser(
        "analyze", help="Check structured fictional evidence on stdin"
    )
    analysis.add_argument("skill", choices=sorted(HELPERS))
    analysis.add_argument("--schema", action="store_true")
    team = sub.add_parser("team", help="Opt-in fictional team workspace")
    team.add_argument("room")
    actions = team.add_subparsers(dest="action", required=True)
    actions.add_parser("pending")
    actions.add_parser("audit")
    actions.add_parser("checkpoint").add_argument("label")
    restore = actions.add_parser("restore")
    restore.add_argument("label")
    restore.add_argument("destination")
    actions.add_parser("review").add_argument("number", type=int)
    for action in AGENT_ACTIONS:
        command = actions.add_parser(action)
        if action == "snapshot":
            command.add_argument("--receiver")
            command.add_argument("--budget", type=int)
        elif action == "search":
            command.add_argument("query")
            command.add_argument("--limit", type=int, default=10)
            command.add_argument("--offset", type=int, default=0)
            command.add_argument("--history", action="store_true")
            command.add_argument(
                "--across-scopes",
                action="store_true",
                help="Find labeled preference candidates by shared topic",
            )
    cont = sub.add_parser("continuity", help="Option C synthetic lab only")
    cont.add_argument("lab")
    cont.add_argument("--model")
    actions = cont.add_subparsers(dest="action", required=True)
    for name in ("init", "health", "pending", "recover", "weekly"):
        actions.add_parser(name)
    for name in ("open", "start", "sync", "stream", "synthesis", "close"):
        c = actions.add_parser(name)
        c.add_argument("session")
        if name != "close":
            c.add_argument("actor", choices=["codex", "claude-code"])
        if name == "open":
            c.add_argument("mode", choices=["work", "discuss", "exclude"])
    actions.add_parser("review").add_argument("number", type=int)
    hist = sub.add_parser("history", help="Read selected local transcripts only")
    hist.add_argument("database")
    hist.add_argument("selection")
    actions = hist.add_subparsers(dest="action", required=True)
    actions.add_parser("synthesize").add_argument("model")
    actions.add_parser("extract").add_argument("model")
    actions.add_parser("list")
    actions.add_parser("search").add_argument("query")
    page = actions.add_parser("read")
    page.add_argument("chat")
    page.add_argument("--offset", type=int, default=0)
    page.add_argument("--char", type=int, default=0)
    add_workspace_options(parser)
    args = parser.parse_args()
    if args.command == "continuity":
        from ..continuity import Lab, Skipped
        from ..knowledge import MiniLM

        if args.vault or args.profile or args.qmd_index:
            parser.error("Use a separate synthetic lab")
        try:
            lab = Lab(args.lab, MiniLM(args.model) if args.model else None)
            if args.action == "open":
                result = lab.authorise(args.session, args.actor, args.mode)
            elif args.action == "start":
                result = lab.start(args.session, args.actor)
            elif args.action == "stream":
                for update in lab.stream(args.session, args.actor, sys.stdin):
                    print(json.dumps(update), flush=True)
                return
            elif args.action == "synthesis":
                payload = json.load(sys.stdin)
                result = lab.synthesis(
                    args.session,
                    args.actor,
                    payload["revision"],
                    payload["packet"],
                    payload["response"],
                )
            elif args.action == "sync":
                payload = json.load(sys.stdin)
                result = lab.sync(
                    args.session, args.actor, payload["revision"], payload["events"]
                )
            elif args.action == "close":
                result = lab.close(args.session)
            elif args.action == "review":
                if not sys.stdin.isatty() or not sys.stdout.isatty():
                    raise PermissionError("Operator terminal required")
                view = next((x for x in lab.pending() if x["id"] == args.number), None)
                if not view:
                    raise ValueError("No matching proposal")
                print(json.dumps(view, indent=2))
                answer = input(
                    f"Type approve {args.number} or reject {args.number}, Enter to cancel: "
                )
                if answer not in (f"approve {args.number}", f"reject {args.number}"):
                    return
                result = lab.decide(args.number, view["digest"], answer.split()[0])
            else:
                result = getattr(lab, args.action)()
        except (
            Skipped,
            OSError,
            ValueError,
            TypeError,
            KeyError,
            sqlite3.Error,
        ) as exc:
            parser.error(str(exc))
        print(json.dumps(result, indent=2))
        return
    if args.command == "history":
        if args.vault or args.profile or args.qmd_index:
            parser.error("History is separate from vault access")
        try:
            h = History(args.database, args.selection)
            if args.action == "synthesize":
                from ..knowledge import MiniLM
                from ..synthesis import synthesize

                payload = json.load(sys.stdin)
                result = synthesize(
                    h, MiniLM(args.model), payload["profile"], payload.get("response")
                )
            elif args.action == "extract":
                from ..knowledge import MiniLM, extract

                result = extract(h, MiniLM(args.model), json.load(sys.stdin))
            elif args.action == "list":
                result = h.list_chats()
            elif args.action == "search":
                result = h.search(args.query)
            else:
                result = h.read(args.chat, args.offset, args.char)
        except (ValueError, OSError, sqlite3.Error) as exc:
            parser.error(str(exc))
        print(json.dumps(result, ensure_ascii=False))
        return
    select_workspace(parser, args)
    start = privacy.coverage_start()
    cmd = args.command
    if cmd in catalog():
        print(guide(cmd))
        return
    if cmd == "analyze":
        if args.schema:
            result = HELPERS[args.skill].model_json_schema()
        else:
            try:
                if hasattr(sys.stdin, "reconfigure"):
                    sys.stdin.reconfigure(encoding="utf-8-sig")
                result = analyze(args.skill, json.load(sys.stdin))
            except (ValueError, RecursionError) as exc:
                parser.error(str(exc))
    elif cmd == "team":
        try:
            result = _team(args)
        except (ValueError, TypeError, OSError, sqlite3.Error, EOFError) as exc:
            parser.error(str(exc))
    elif cmd == "search":
        result = search(args.value, project=args.project)
    elif cmd == "links":
        result = graph(path=args.path, target=args.target)
    elif cmd == "board":
        result = requests(args.receiver)
    elif cmd == "briefing":
        result = briefing(args.project)
    elif cmd == "read":
        try:
            result = read_window(args.value, args.offset, args.limit)
        except ValueError as exc:
            parser.error(str(exc))
        if result is None:
            parser.error("Unavailable in lab")
    elif cmd == "compare":
        result = compare(*args.texts)
    else:
        result = commands[cmd]()
    if cmd in {"board", "briefing", "search", "links"}:
        result = privacy.with_coverage(result, start)
    if cmd == "team" and args.action == "snapshot" and args.budget is not None:
        print(json.dumps(result, separators=(",", ":"), ensure_ascii=False))
    else:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    if cmd in ("check", "doctor") and not result["ok"]:
        return 1
    if (
        cmd == "analyze"
        and args.skill == "evaluate"
        and not args.schema
        and not all(r["passed"] for r in result["results"])
    ):
        return 1
    if cmd == "test" and not all(x["passed"] for x in result):
        return 1
