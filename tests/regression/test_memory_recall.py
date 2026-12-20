import importlib
import json
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest

from aura_mind.cli.main import main
from aura_mind.engines.context import briefing
from aura_mind.engines.search import search
from aura_mind.mcp.server import aura_search


def put(lab, path, body):
    (lab / path).write_text(
        "---\nstatus: approved\nprivate: false\n---\n" + body, encoding="utf8"
    )


def test_body_only_context_and_scoped_requests(lab):
    put(lab, "projects/ColdStart.md", "2025-02-11 Solstice handoff. Proof with Anika.")
    put(lab, "projects/Other.md", "Other project links to [[Solstice]]")
    put(lab, "projects/Else.md", "Solstices have no bearing here.")
    put(lab, "board/Queue.md", "- [ ] Review [[Solstice]]\n- [ ] Unrelated task")
    result = briefing("solstice")
    assert result["open_requests"] == 1
    assert "Proof with Anika" in result["text"]
    assert "Unrelated" not in result["text"]
    assert "Other.md" not in result["text"] and "Else.md" not in result["text"]


@pytest.mark.parametrize(
    "singular,plural",
    [
        ("invitation", "invitations"),
        ("box", "boxes"),
        ("copy", "copies"),
        ("proof", "proofs"),
    ],
)
def test_plural_both_directions(lab, singular, plural):
    put(lab, "projects/Orchid.md", f"Orchid {singular}\nOrchid {plural}")
    for text in [singular, plural]:
        assert [x["line"] for x in search(f"Orchid {text}")] == [5, 6]


def test_scope_and_cross_project_distractors(lab, monkeypatch, capsys):
    put(lab, "projects/Shore.md", "2025-09-01 Sandbar launch team discussed funding.")
    put(lab, "board/Spark.md", "Saffron launch proposal, no sign-off. See [[Sandbar]].")
    put(lab, "projects/Other.md", "Other launch with authorized sign-off.")
    assert not search("Sandbar authorized sign-off")
    assert not search("sandbar authorized sign-off")
    assert not search("sign-off", project="Sandbar")
    assert not search("launch", project=" ")
    hits = aura_search("launch", project="Sandbar")
    assert [r["path"] for r in hits] == ["projects/Shore.md"]
    monkeypatch.setattr(
        sys, "argv", ["aura", "search", "launch", "--project", "Sandbar"]
    )
    assert not main()
    assert json.loads(capsys.readouterr().out) == hits


def test_calendar_year_and_receipt(lab):
    put(
        lab,
        "wiki/Receipt.md",
        "2025-10-22 Atlas batch KS-2024.\n2024-12-01 Birch sample KS/2025.",
    )
    assert search("2024 Birch")[0]["line"] == 6
    assert [r["line"] for r in search("2024")] == [6]
    assert [r["line"] for r in search("2025")] == [5]
    assert [r["line"] for r in search("KS-2024")] == [5]
    assert [r["line"] for r in search("KS/2025")] == [6]
    assert not search("KS-2025")


@pytest.fixture
def client(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "installer"))
    module = importlib.import_module("session")
    monkeypatch.setattr(module.time, "sleep", lambda delay: None)
    return module


def test_model_warning_is_failure_and_retries_once(client, monkeypatch):
    warning = "⚠ failed to construct executor: plan model not specified; you must specify a valid model"
    with pytest.raises(client.MissingModel):
        client._check_answer(warning, False)
    attempts = Mock(side_effect=[client.MissingModel(), "ready"])
    monkeypatch.setattr(client, "_acp", attempts)
    assert client.antigravity(None, None, "test", {}) == "ready"
    assert attempts.call_count == 2
    attempts = Mock(side_effect=client.MissingModel())
    monkeypatch.setattr(client, "_acp", attempts)
    with pytest.raises(client.MissingModel):
        client.antigravity(None, None, "test", {})
    assert attempts.call_count == 2


def test_no_replay_after_tool_activity(client, monkeypatch):
    attempts = Mock(
        side_effect=lambda *args: client._check_answer("plan model not specified", True)
    )
    monkeypatch.setattr(client, "_acp", attempts)
    with pytest.raises(RuntimeError):
        client.antigravity(None, None, "test", {})
    assert attempts.call_count == 1
    with pytest.raises(RuntimeError):
        client._check_answer("", True)


def test_scope_before_limit(lab):
    put(lab, "board/Mixed.md", "Other launch\nSandbar launch")
    hits = search("launch", limit=1, project="Sandbar")
    assert [r["excerpt"] for r in hits] == ["Sandbar launch"]


def test_acp_model_failure_in_successful_response(
    client, monkeypatch, tmp_path, capsys
):
    from io import BytesIO

    def fake_process(answer):
        messages = [
            {"id": 1, "result": {}},
            {"id": 2, "result": {"sessionId": "lab"}},
            {
                "method": "session/update",
                "params": {
                    "update": {
                        "sessionUpdate": "agent_message_chunk",
                        "content": {"text": answer},
                    }
                },
            },
            {"id": 3, "result": {"stopReason": "end_turn"}},
        ]
        return Mock(
            stdin=BytesIO(),
            stdout=BytesIO(b"".join(json.dumps(m).encode() + b"\n" for m in messages)),
        )

    start = Mock(
        side_effect=[
            fake_process("⚠ failed to construct executor: plan model not specified"),
            fake_process("Verified answer"),
        ]
    )
    monkeypatch.setattr(client.subprocess, "Popen", start)
    client.antigravity(tmp_path, tmp_path / "server", "check", {})
    assert start.call_count == 2
    assert capsys.readouterr().out.strip() == "Verified answer"
