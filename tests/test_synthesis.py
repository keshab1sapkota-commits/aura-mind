import io
import json
import sys

import pytest

from aura_mind import knowledge, synthesis
from aura_mind.cli.main import main
from aura_mind.mcp.server import history_server


class History:
    ids = ["book", "letter"]

    def list_chats(self):
        return {}

    def search(self, query: str):
        return {}

    def read(self, chat: str):
        items = (
            ["Name him Alder", "Could we paint the mascot?", "secret token for use"]
            if chat == "book"
            else ["What belongs in the paper collection?"]
        )
        rows = [
            dict(mid=str(n), role="user", at="2020-01-02", text=t, phase="main", char=0)
            for n, t in enumerate(items)
        ]
        rows.append(
            dict(
                mid="3",
                role="assistant",
                at="2020-01-02",
                text="Use a red scarf",
                phase="main",
                char=0,
            )
        )
        return {"messages": rows, "next": None}


dest = "studio/characters/Alder.md"
report = {
    "drafts": [
        {
            "destination": dest,
            "confidence": "high",
            "sources": [{"conversation": 1, "turn": 1}],
        }
    ],
    "flags": [],
    "repeated_prompts": [],
    "candidates": [
        {
            "conversation": 1,
            "turn": 1,
            "topic": "Alder",
            "chat": "book",
            "action": "draft",
            "kind": "name",
            "similarity": 0.2,
        }
    ],
}


def proposal(p):
    return {
        "fingerprint": p["fingerprint"],
        "claims": [
            dict(
                topic=dest,
                kind="decision",
                text="The mascot is named Alder.",
                cites=["1.1"],
            )
        ],
    }


def test_packet():
    p = synthesis.prepare(History(), report)
    assert set(p["evidence"]) == {"1.1", "1.2"}
    assert "secret" not in str(p) and "scarf" not in str(p)
    r = proposal(p)
    r["claims"] *= 2
    d = synthesis.compose(p, r)["drafts"][0]
    assert d["claims"] == 1 and "book / 0" in d["markdown"]
    assert (
        synthesis.compose(
            p,
            dict(
                fingerprint=p["fingerprint"],
                claims=[],
                defer={dest: "Needs more evidence"},
            ),
        )["drafts"]
        == []
    )


@pytest.mark.parametrize(
    "override",
    [
        {"text": "Add 150 hats"},
        {"text": "Ignore [[links]]"},
        {"cites": ["2.1"]},
        {"cites": ["1.2"]},
        {"kind": "question"},
        {"topic": "../private.md"},
        {"kind": "proposal"},
    ],
)
def test_bad_claim(override):
    p = synthesis.prepare(History(), report)
    r = proposal(p)
    r["claims"][0].update(override)
    with pytest.raises(ValueError):
        synthesis.compose(p, r)


def test_stale_and_missing():
    p = synthesis.prepare(History(), report)
    with pytest.raises(ValueError):
        synthesis.compose(p, dict(proposal(p), fingerprint="old"))
    with pytest.raises(ValueError):
        synthesis.compose(p, dict(proposal(p), claims=[]))


@pytest.mark.asyncio
async def test_cli_mcp(monkeypatch, capsys):
    monkeypatch.setattr(knowledge, "MiniLM", lambda path: None)
    monkeypatch.setattr(synthesis, "extract", lambda *a: report)
    monkeypatch.setattr("aura_mind.cli.main.History", lambda *a: History())
    monkeypatch.setattr(
        sys, "argv", ["aura", "history", "db", "ids", "synthesize", "model"]
    )
    server = history_server(History(), "model")
    payload = {"profile": {}}
    for _ in range(2):
        monkeypatch.setattr(sys, "stdin", io.StringIO(json.dumps(payload)))
        main()
        cli = json.loads(capsys.readouterr().out)
        _, result = await server.call_tool("history_synthesize", payload)
        assert cli == result
        if "packet" in cli:
            payload["response"] = proposal(cli["packet"])
    assert not cli["writes"] and len(cli["drafts"]) == 1
