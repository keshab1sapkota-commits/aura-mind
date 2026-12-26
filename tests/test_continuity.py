import asyncio
import json
import sys
from concurrent.futures import ThreadPoolExecutor

import pytest

from aura_mind import continuity as c
from aura_mind.cli.main import main
from aura_mind.mcp.server import TeamServer

A = ("dawn", "codex")
B = ("dusk", "claude-code")


@pytest.fixture
def lab(tmp_path, monkeypatch):
    monkeypatch.setattr(c, "BASE", tmp_path / "labs")
    lab = c.Lab("iris")
    lab.init()
    for pair in (A, B):
        lab.authorise(*pair, "work")
    return lab


def fact(text="Iris uses 3 sheets.", topic="paper", message="x"):
    return dict(
        message=message, kind="finding", topic=topic, text=text, evidence="Spec A"
    )


def decide(lab, action="approve", i=0):
    item = lab.pending()[i]
    return lab.decide(item["id"], item["digest"], action)


@pytest.mark.parametrize("first,second", [(A, B), (B, A)])
def test_shared(lab, first, second):
    event = fact()
    assert lab.sync(*first, 0, [event])["results"] == ["new"]
    assert lab.sync(*first, 0, [event])["results"] == ["replay"]
    assert lab.sync(*second, 0, [fact("IRIS uses   3 sheets", "alias")])["results"] == [
        "repeat"
    ]
    assert not lab.start(*second)["approved"]
    assert len(lab.pending()) == 1
    decide(lab)
    assert lab.start(*second)["approved"][0]["body"] == event["text"]
    assert lab.sync(*second, 2, [fact(message="next")])["results"] == ["repeat"]
    assert not lab.pending()
    assert (lab.vault / "wiki/paper.md").is_file()
    assert not lab.health()["orphans"]
    assert not next(iter(lab.weekly().values()))["drift"]


def test_concurrent(lab):
    with ThreadPoolExecutor(2) as pool:
        out = list(pool.map(lambda p: lab.sync(*p, 0, [fact()])["results"][0], (A, B)))
    assert sorted(out) == ["new", "repeat"]
    assert len(lab.pending()) == 1
    with pytest.raises(ValueError, match="Stale"):
        lab.sync(*B, 0, [fact("Unrelated task")])
    assert lab.health()["processed"] == 2


def test_conflicting(lab):
    lab.sync(*A, 0, [fact()])
    old = lab.pending()[0]
    lab.sync(*B, 1, [fact("Iris uses 4 sheets.", "alternate")])
    with pytest.raises(ValueError, match="changed"):
        lab.decide(1, old["digest"], "approve")
    assert "conflict" in lab.pending()[1]["reason"]
    decide(lab)
    with pytest.raises(ValueError, match="Overlapping"):
        decide(lab)
    decide(lab, "reject")
    assert lab.sync(*A, 4, [fact("Iris uses 4 sheets.", message="y")])["results"] == [
        "suppressed"
    ]
    lab.sync(*B, 4, [fact("Iris uses 5 sheets.", message="z")])
    decide(lab)
    assert len(lab.health()["approved"]) == 1
    assert "5 sheets" in (lab.vault / "wiki/paper.md").read_text()


def test_edited(lab):
    lab.sync(*A, 0, [fact()])
    lab.sync(*A, 1, [fact("Iris uses 6 sheets.")])
    assert len(lab.pending()) == 1
    assert lab.sync(*A, 2, [fact()])["results"] == ["replay"]
    assert lab.pending()[0]["body"] == "Iris uses 6 sheets."
    lab.sync(*A, 2, [dict(kind="excluded", message="x", text="Iris uses 6 sheets.")])
    assert not lab.pending()
    assert lab.sync(*B, 3, [fact("Iris uses 6 sheets.")])["results"] == ["excluded"]
    assert lab.sync(*A, 3, [fact("Changed again")])["results"] == ["excluded"]


@pytest.mark.parametrize("pair", [A, B])
def test_policy(lab, pair):
    for mode in ("discuss", "exclude"):
        lab.authorise(mode, pair[1], mode)
        assert lab.sync(mode, pair[1], 0, [fact()])["status"] == "skipped"
    assert lab.sync(*pair, 0, [dict(fact(), kind="discussion")])["results"] == [
        "ignored"
    ]
    assert lab.health()["processed"] == 0
    for i, body in enumerate(
        [
            "Learning German",
            "AI influencer",
            "shopping",
            "medical history",
            "translations",
            "personal documents",
            "casual chat",
            "financial",
            "troubleshooting",
        ]
    ):
        assert lab.sync(*pair, 0, [fact(body, message=str(i))])["results"] == [
            "excluded"
        ]
        assert body.encode() not in lab.path.read_bytes()
    assert not list(lab.vault.rglob("*.md"))
    with pytest.raises(PermissionError):
        lab.start(pair[0], B[1] if pair == A else A[1])
    lab.close(pair[0])
    assert lab.sync(*pair, 0, [fact()])["status"] == "skipped"


def test_interrupt(lab, monkeypatch):
    with monkeypatch.context() as m:

        def fail(*args):
            raise OSError("interrupted")

        m.setattr(c, "write_file", fail)
        with pytest.raises(OSError):
            lab.sync(*A, 0, [fact()])
    assert lab.health()["recovery_due"] == 1
    lab.recover()
    assert lab.sync(*A, 0, [fact()])["results"] == ["replay"]
    assert lab.health()["recovery_due"] == 0
    decide(lab)
    page = lab.vault / "wiki/index.md"
    page.write_text("[[wiki/missing]]")
    assert lab.health()["broken_links"] == ["wiki/missing"]
    assert lab.health()["orphans"] == ["wiki/paper"]
    with pytest.raises(ValueError, match="edited"):
        lab.sync(*B, 2, [fact()])
    assert page.read_text() == "[[wiki/missing]]"


@pytest.mark.parametrize(
    "bad",
    [
        fact(topic="../wiki"),
        fact(topic="index"),
        fact("[[evil]]"),
        fact("<script>"),
        dict(fact(), extra=True),
        fact(topic="nul"),
        fact("two\nlines"),
    ],
)
def test_batch_rollback(lab, bad):
    with pytest.raises(ValueError):
        lab.sync(*A, 0, [fact(message="a"), bad])
    assert lab.health()["processed"] == 0
    with pytest.raises(ValueError):
        c.Lab("../real")
    with pytest.raises(FileExistsError):
        lab.init()
    with pytest.raises(ValueError):
        c.Lab("iris", object()).health()


@pytest.mark.parametrize("pair", [A, B])
def test_client(lab, pair):
    async def run():
        app = c.client(TeamServer("test"), lab, *pair)
        assert {t.name for t in await app.list_tools()} == {
            "memory_start",
            "memory_checkpoint",
        }
        with pytest.raises(ValueError):
            await app.call_tool("memory_checkpoint", dict(fact(), revision=True))
        with pytest.raises(ValueError):
            await app.call_tool("review", {})
        await app.call_tool("memory_start", {})
        await app.call_tool("memory_checkpoint", dict(fact(), revision=0))
        await app.call_tool(
            "memory_checkpoint", dict(fact(), kind="test", message="t", revision=1)
        )
        await app.call_tool(
            "memory_checkpoint",
            dict(
                kind="handoff", message="h", text="Done", next_step="Fold", revision=2
            ),
        )

    asyncio.run(run())
    state = lab.health()
    assert state["revision"] == 3 and len(state["tests"]) == 1
    assert state["handoff"][0]["next_step"] == "Fold"
    assert not state["drift"] and not state["orphans"]


def test_cli(lab, monkeypatch, capsys):
    from io import StringIO

    monkeypatch.setattr(sys, "argv", ["aura", "continuity", "iris", "sync", *A])
    monkeypatch.setattr(
        sys, "stdin", StringIO(json.dumps(dict(revision=0, events=[fact()])))
    )
    main()
    assert json.loads(capsys.readouterr().out)["results"] == ["new"]
    monkeypatch.setattr(sys, "argv", ["aura", "continuity", "iris", "review", "1"])
    with pytest.raises(SystemExit):
        main()
    assert not lab.health()["approved"]


@pytest.mark.parametrize("pair", [A, B])
def test_feed(lab, pair):
    lines = [
        json.dumps(dict(revision=0, events=[fact()])),
        json.dumps(dict(revision=1, events=[dict(fact(), message="t", kind="test")])),
    ]
    results = list(lab.stream(*pair, lines))
    assert [r["revision"] for r in results] == [0, 1, 2]
    assert [r["results"] for r in list(lab.stream(*pair, lines))[1:]] == [
        ["replay"],
        ["replay"],
    ]
    other = B if pair == A else A
    lab.sync(*other, 2, [dict(fact(), message="t", kind="test")])
    body = (lab.vault / "studio/projects/Project.md").read_text(encoding="utf-8")
    assert body.count("Spec A") == 1 and "codex/" in body and "claude-code/" in body


def test_packet(lab):
    topic = "wiki/workflows/Binding.md"
    packet = dict(
        topics={topic: dict(primary=["1.2"], allowed=["1.2"], confidence="high")},
        evidence={
            "1.2": dict(
                chat="codex:abc", mid="def", text="Use copper binding.", at="2026-01-02"
            )
        },
        flags=0,
    )
    packet["fingerprint"] = c.digest(packet)
    response = dict(
        fingerprint=packet["fingerprint"],
        claims=[
            dict(topic=topic, kind="context", text="Use copper binding.", cites=["1.2"])
        ],
    )
    assert lab.synthesis(*A, 0, packet, response)["results"] == ["new"]
    assert lab.synthesis(*B, 1, packet, response)["results"] == ["repeat"]
    assert lab.pending()[0]["topic"] == "binding"
    packet["flags"] = 2
    with pytest.raises(ValueError):
        lab.synthesis(*A, 1, packet, response)


def test_week(lab, monkeypatch):
    monkeypatch.setattr(c, "now", lambda: "2026-01-01T10:00:00")
    lab.sync(*A, 0, [fact()])
    monkeypatch.setattr(c, "now", lambda: "2026-01-10T10:00:00")
    lab.sync(*B, 1, [fact()])
    assert len(lab.weekly()) == 2


def test_cross_session_withdrawal(lab):
    lab.sync(*A, 0, [fact()])
    lab.sync(*B, 1, [dict(fact(), kind="excluded")])
    assert not lab.pending()
    lab.close(A[0])
    with pytest.raises(PermissionError):
        lab.start(*A)


def test_grouped_reports(lab):
    for rev, pair in enumerate((A, B)):
        lab.sync(*pair, rev, [dict(fact(), kind="test")])
    (report,) = lab.start(*A)["tests"]
    assert len(report["sources"]) == 2
    lab.sync(*B, 2, [dict(fact("Fail"), kind="test")])
    assert len(lab.start(*A)["tests"]) == 2
