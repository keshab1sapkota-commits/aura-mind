import json
import sys
from pathlib import Path

import pytest

from aura_mind.cli.main import main
from aura_mind.core.vault import read
from aura_mind.mcp.server import aura_search

HEADER = b"---\nstatus: approved\nprivate: false\n"


@pytest.mark.parametrize(
    "broken",
    [
        HEADER + b"created: 2026-02-30\n---\nHidden",
        b"---\nprivate: true\ncreated: 2026-02-30\n---\nHidden",
        HEADER + b"---\n\xffHidden",
        HEADER + b"labels: " + b"[" * 1500 + b"]" * 1500 + b"\n---\nHidden",
        HEADER + b"labels: [\n---\nHidden",
        HEADER + b"x: !!int ''\n---\nHidden",
        b"---\nstatus: approved\nprivate: !!bool perhaps\n---\nHidden",
        HEADER + b"x: !!timestamp soon\n---\nHidden",
        None,
    ],
    ids=[
        "date",
        "private-date",
        "encoding",
        "nesting",
        "syntax",
        "int",
        "bool",
        "timestamp",
        "io",
    ],
)
def test_one_bad_note_does_not_stop_cli_or_mcp(lab, monkeypatch, capsys, broken):
    bad = lab / "wiki/Bad.md"
    bad.write_bytes(broken or HEADER + b"---\nHidden")
    (lab / "wiki/Good.md").write_bytes(HEADER + b"---\nFound")
    if broken is None:
        original = Path.open

        def open_file(path, *args, **kwargs):
            if path == bad:
                raise PermissionError("unreadable")
            return original(path, *args, **kwargs)

        monkeypatch.setattr(Path, "open", open_file)
    monkeypatch.setattr(sys, "argv", ["aura", "search", "Found Hidden"])
    assert not main()
    hits = json.loads(capsys.readouterr().out)
    assert [h["path"] for h in hits] == ["wiki/Good.md"]
    assert aura_search("Found Hidden") == hits
    assert read("wiki/Bad.md") is None


@pytest.mark.parametrize(
    "fields",
    [
        "private: true\nprivate: false\nstatus: approved",
        "private: false\nprivate: true\nstatus: approved",
        "status: pending\nstatus: approved\nprivate: false",
        "status: approved\nstatus: pending\nprivate: false",
        'private: false\n"private": false\nstatus: approved',
        "status: approved\nprivate: false\nextra: {a: 1, a: 2}",
        "<<: {private: true}\nprivate: false\nstatus: approved",
        "Private: true\nprivate: false\nstatus: approved",
        "private: false\nPRIVATE: true\nstatus: approved",
        "status: approved\nStatus: pending\nprivate: false",
        "status: approved\nprivate: false\nextra: {Name: a, name: b}",
    ],
)
def test_ambiguous_properties_always_hide_note(lab, fields):
    (lab / "wiki/Conflict.md").write_text(
        f"---\n{fields}\n---\nAmbiguous", encoding="utf-8"
    )
    assert read("wiki/Conflict.md") is None
    assert aura_search("Ambiguous") == []
