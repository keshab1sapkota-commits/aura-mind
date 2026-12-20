import io
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from aura_mind import team


def operator(room):
    return team.Room(room.name, actor="operator", channel="cli")


@pytest.fixture
def room(tmp_path, monkeypatch):
    monkeypatch.setattr(team, "ROOT", tmp_path / "rooms")
    return team.Room("paper")


def handoff(room, rev=0, done="Cover approved"):
    return room.handoff(
        rev, "Codex", done, "Proof the foldout", "Wet proof pending", "P7 signed"
    )


def test_board_closure_and_recovery(room):
    handoff(room)
    room.assign(1, "T41", "Codex", "Claude", "Verify the quantity")
    with pytest.raises(PermissionError):
        room.complete(2, "T41", "Other", "wrong")
    assert room.snapshot("Claude")["open"][0]["id"] == "T41"
    assert not room.snapshot("Codex")["open"]
    room.complete(2, "T41", "Claude", "480 sheets")
    with pytest.raises(ValueError):
        room.complete(3, "T41", "Claude", "again")
    with pytest.raises(ValueError):
        room.assign(3, "T41", "Claude", "Codex", "duplicate")
    state = team.Room("paper").snapshot()
    assert state["open"] == []
    assert state["closed"][0]["reply"] == "480 sheets"
    assert state["closed"][0]["sender"] == "Codex"
    assert state["handoff"]["completed"] == ["Cover approved", "T41: 480 sheets"]
    handoff(room, 3, "Samples ordered")
    assert room.snapshot()["handoff"]["completed"] == [
        "Cover approved",
        "T41: 480 sheets",
        "Samples ordered",
    ]
    assert team.Room("another").snapshot()["revision"] == 0


def test_pending_and_rejection_are_not_memory(room):
    handoff(room)
    room.propose(1, "Claude", "KITE-73", "Printer P7")
    assert "KITE-73" not in str(room.snapshot())
    assert room.search("KITE") == []
    review = room.review(2)
    assert review["claim"] == "KITE-73"
    with pytest.raises(PermissionError):
        operator(room).decide(2, review["digest"], "yes")
    operator(room).decide(2, review["digest"], "reject 2")
    assert room.search("KITE") == []
    with pytest.raises(ValueError):
        operator(room).decide(2, review["digest"], "approve 2")


def test_only_reviewed_evidence_is_published(room):
    handoff(room)
    room.propose(1, "Claude", "KITE-73", "Printer P7")
    with pytest.raises(ValueError):
        operator(room).decide(2, "invalid", "approve 2")
    operator(room).decide(2, room.review(2)["digest"], "approve 2")
    assert team.Room("paper").search("kite")[0]["claim"] == "KITE-73"
    room.propose(3, "Claude", "Unverified", "Printer P7")
    original = room.review(4)
    handoff(room, 4, "Printer changed")
    with pytest.raises(ValueError):
        operator(room).decide(4, original["digest"], "approve 4")
    assert not room.search("Unverified")


def test_parallel_updates_reject_stale_base(room):
    gate = Barrier(2)

    def submit(name):
        gate.wait(5)
        try:
            team.Room("paper").assign(0, name, "Kai", "Eli", "verify")
            return True
        except team.Conflict:
            return False

    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(submit, ["one", "two"])) == [False, True]
    assert room.snapshot()["revision"] == 1


def test_same_task_cannot_receive_two_final_replies(room):
    room.assign(0, "B12", "Lee", "Jaya", "Check proof")
    gate = Barrier(2)

    def finish(reply):
        gate.wait(5)
        try:
            team.Room("paper").complete(1, "B12", "Jaya", reply)
            return reply
        except team.Conflict:
            return None

    with ThreadPoolExecutor(2) as pool:
        winners = [x for x in pool.map(finish, ["ready", "hold"]) if x]
    state = room.snapshot()
    assert len(winners) == 1
    assert [t["reply"] for t in state["closed"]] == winners
    assert state["revision"] == 2 and not state["open"]


def test_linked_store_rejected(room, tmp_path):
    team.ROOT.mkdir()
    source = tmp_path / "other"
    source.write_bytes(b"untouched")
    room.path.hardlink_to(source)
    with pytest.raises(PermissionError):
        room.snapshot()
    assert source.read_bytes() == b"untouched"


def test_no_agent_decision_via_json(room, monkeypatch):
    from aura_mind.cli.main import main

    monkeypatch.setattr(sys, "argv", ["aura", "team", "paper", "propose"])
    monkeypatch.setattr(
        sys,
        "stdin",
        io.StringIO(
            json.dumps(
                dict(revision=0, author="A", claim="x", source="y", approved=True)
            )
        ),
    )
    with pytest.raises(SystemExit):
        main()
    assert room.snapshot()["revision"] == 0 and room.pending() == []


@pytest.mark.parametrize("name", ["..", "../wiki", "C:/vault", "room.db", "/tmp", ""])
def test_room_is_not_a_path(name):
    with pytest.raises(ValueError):
        team.Room(name)


def test_review_requires_interactive_confirmation(room, monkeypatch, capsys):
    from aura_mind.cli.main import main

    room.propose(0, "Lee", "cobalt", "signed sample")
    monkeypatch.setattr(sys, "argv", ["aura", "team", "paper", "review", "1"])
    stream = io.StringIO("approve 1\n")
    monkeypatch.setattr(sys, "stdin", stream)
    with pytest.raises(SystemExit) as exc:
        main()
    assert exc.value.code != 0 and not room.search("cobalt")
    monkeypatch.setattr(stream, "isatty", lambda: True)
    monkeypatch.setattr(sys.stdout, "isatty", lambda: True)
    assert not main()
    assert "cobalt" in capsys.readouterr().out
    assert room.search("cobalt")[0]["proposal"] == 1


@pytest.mark.asyncio
async def test_team_mcp_isolated(room):
    code = """import sys
from pathlib import Path
from aura_mind import team
from aura_mind.mcp import server
team.ROOT=Path(sys.argv.pop(1))
# Simulate a known peer for this cross-platform transport test.
server.peer_identity=lambda: "Lee"
server.main()"""
    params = StdioServerParameters(
        command=sys.executable, args=["-c", code, str(team.ROOT), "--team", "paper"]
    )
    async with stdio_client(params) as (reader, writer):
        async with ClientSession(reader, writer) as client:
            await client.initialize()
            names = {t.name for t in (await client.list_tools()).tools}
            info = await client.call_tool("aura_status", {})
            access = json.loads(info.content[0].text)
            assert access["can_propose"] and access["room"] == "paper"
            assert access["first_write_creates_room"] and not access["vault_writes"]
            assert "aura_read" in names
            assert {n for n in names if n.startswith("team_")} == {
                "team_snapshot",
                "team_check_summary",
                "team_search",
                "team_assign",
                "team_complete",
                "team_handoff",
                "team_propose",
            }
            args = dict(revision=0, author="Lee", claim="cobalt", source="sample")
            for bad in (
                dict(approved=True),
                dict(author="Other"),
                dict(actor="Lee"),
                dict(revision=False),
                dict(revision="0"),
                dict(supersedes=True),
            ):
                assert (await client.call_tool("team_propose", {**args, **bad})).isError
                assert not room.pending()
            checked = await client.call_tool(
                "team_check_summary", {"text": "keep this short", "max_words": 2}
            )
            assert not checked.isError
            assert json.loads(checked.content[0].text) == {
                "words": 3,
                "within_limit": False,
                "over_by": 1,
            }
            assert (
                await client.call_tool(
                    "team_check_summary", {"text": "sample", "max_words": True}
                )
            ).isError
            receipt = await client.call_tool("team_propose", args)
            assert not receipt.isError
            assert json.loads(receipt.content[0].text) == {
                "revision": 1,
                "event": "propose",
                "proposal": 1,
                "status": "pending",
            }
            assert (await client.call_tool("team_propose", args)).isError
            assert (await client.call_tool("team_decide", {"number": 1})).isError
            assert "cobalt" not in str(
                await client.call_tool("team_search", {"query": "cobalt"})
            )
            operator(room).decide(1, room.review(1)["digest"], "approve 1")
            assert "cobalt" in str(
                await client.call_tool("team_search", {"query": "cobalt"})
            )
            duplicate = await client.call_tool("team_propose", {**args, "revision": 2})
            assert json.loads(duplicate.content[0].text) == {
                "revision": 2,
                "event": "duplicate",
                "duplicate_of": 1,
                "proposal": 1,
                "status": "approved",
            }
            change = dict(args, revision=2, claim="violet", supersedes=1)
            assert not (await client.call_tool("team_propose", change)).isError
            operator(room).decide(3, room.review(3)["digest"], "approve 3")
            for history in (False, True):
                result = await client.call_tool(
                    "team_search",
                    {"query": "cobalt", "history": history, "offset": 0, "limit": 1},
                )
                assert (
                    not result.isError and ("cobalt" in str(result.content)) == history
                )
            room.propose(4, "Lee", "Project scope: cobalt covers", "Paper")
            operator(room).decide(5, room.review(5)["digest"], "approve 5")
            found = await client.call_tool(
                "team_search", {"query": "cover material", "across_scopes": True}
            )
            assert not found.isError and "cobalt covers" in str(found.content)
            assert not (
                await client.call_tool("team_snapshot", {"budget": 512})
            ).isError


@pytest.mark.asyncio
async def test_unknown_stdio_peer_is_read_only(room):
    code = """import sys
from pathlib import Path
from aura_mind import team
from aura_mind.mcp.server import main
team.ROOT=Path(sys.argv.pop(1))
main()"""
    params = StdioServerParameters(
        command=sys.executable, args=["-c", code, str(team.ROOT), "--team", "paper"]
    )
    async with stdio_client(params) as streams:
        async with ClientSession(*streams) as client:
            await client.initialize()
            assert {
                t.name
                for t in (await client.list_tools()).tools
                if t.name.startswith("team_")
            } == {
                "team_search",
                "team_snapshot",
                "team_check_summary",
            }
            assert (
                await client.call_tool(
                    "team_propose",
                    dict(revision=0, author="codex", claim="x", source="y"),
                )
            ).isError
    assert not room.audit()


@pytest.mark.parametrize("agent", ["codex", "claude-code", "antigravity"])
def test_bound_identity_and_audit(room, agent):
    room.assign(0, "G19", "Operator", "Reviewer", "Check")
    client = team.Room("paper", actor=agent, channel="mcp")
    for action, args in [
        (client.assign, ("G20", "Reviewer", "Ria", "Check")),
        (client.complete, ("G19", "Reviewer", "reply")),
        (client.propose, ("Reviewer", "claim", "source")),
        (client.handoff, ("Reviewer", "done", "next", "blocked", "source")),
    ]:
        with pytest.raises(PermissionError, match="connected client"):
            action(1, *args)
    assert room.snapshot()["revision"] == 1
    assert room.snapshot()["open"][0]["id"] == "G19"
    with pytest.raises(ValueError, match="sensitive"):
        client.propose(1, agent, "password=Needle", "Glass")
    client.handoff(1, agent.upper(), "approved", "proof", "waiting", "RC21")
    assert room.snapshot()["handoff"]["author"] == agent
    entry = room.audit()[-1]
    assert entry["actor"] == agent and entry["channel"] == "mcp"
    assert entry["utc"].endswith("+00:00") and entry["session"] == client.session
    assert entry["reference"] == "RC21" and entry["revision"] == 2
    assert "_audit" not in str(room.snapshot())
    room.checkpoint("copy")
    room.restore("copy", "recovered")
    assert team.Room("recovered").audit() == room.audit()


def test_cli_cannot_claim_client_and_legacy_events_are_distinct(
    room, monkeypatch, capsys
):
    from aura_mind.cli.main import main

    with room._transaction(True) as (db, _):
        db.execute(
            "INSERT INTO events VALUES(1,'handoff',?)",
            (json.dumps(dict(author="codex", done="legacy", evidence="E1")),),
        )
    monkeypatch.setattr(sys, "argv", ["aura", "team", "paper", "propose"])
    monkeypatch.setattr(
        sys,
        "stdin",
        io.StringIO(
            json.dumps(dict(author="codex", revision=1, claim="new", source="doc"))
        ),
    )
    with pytest.raises(SystemExit):
        main()
    monkeypatch.setattr(sys, "argv", ["aura", "team", "paper", "audit"])
    assert not main()
    records = json.loads(capsys.readouterr().out)
    assert (
        len(records) == 1
        and records[0]["channel"] == "legacy"
        and records[0]["actor"] is None
    )
