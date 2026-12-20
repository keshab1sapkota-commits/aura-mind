import json
import sys
from pathlib import Path

import pytest

from aura_mind.cli.main import main
from aura_mind.core.privacy import MAX_BYTES
from aura_mind.engines.health import check

NOTE = b"---\nstatus: approved\nprivate: false\n---\nSample"


@pytest.mark.parametrize("command", ["check", "doctor"])
def test_empty_lab_fails_with_counts_only(lab, command, monkeypatch, capsys):
    wiki = lab / "wiki"
    (wiki / "Hidden.md").write_bytes(NOTE.replace(b"false", b"true"))
    (wiki / "Pending.md").write_bytes(NOTE.replace(b"approved", b"pending"))
    (wiki / "Broken.md").write_bytes(b"---\ncreated: 2026-02-30\n---\nSample")
    (wiki / "Bytes.md").write_bytes(b"\xff")
    (wiki / "Large.md").write_bytes(NOTE.ljust(MAX_BYTES + 1))
    (wiki / "Wrong.name.md").write_bytes(NOTE)
    (wiki / "Unmarked.md").write_bytes(b"Sample")
    nested = wiki / "Nested"
    nested.mkdir()
    (nested / "Nested.md").write_bytes(NOTE)
    monkeypatch.setattr(sys, "argv", ["aura", command])
    assert main() == 1
    output = capsys.readouterr().out
    assert ".md" not in output and "Sample" not in output
    report = json.loads(output)
    assert report["notes"] == 0
    assert report["ok"] is False
    assert report["skipped"] == {
        "restricted": 2,
        "invalid_metadata": 2,
        "invalid_encoding": 1,
        "oversized": 1,
        "unsupported_name": 1,
        "nested_folder": 1,
    }


def test_partial_results_and_io_error(lab, monkeypatch):
    (lab / "wiki/Good.md").write_bytes(NOTE.ljust(65536))
    original = Path.iterdir

    def list_folder(path):
        if path == lab / "projects":
            raise PermissionError
        return original(path)

    monkeypatch.setattr(Path, "iterdir", list_folder)
    report = check()
    assert report["notes"] == 1
    assert report["skipped"] == {"unreadable": 1}
    assert report["ok"] is False and report["incomplete"]


def test_rejected_hardlink_is_counted(lab):
    source = lab / "board/Source.md"
    source.write_bytes(NOTE)
    (lab / "wiki/Linked.md").hardlink_to(source)
    report = check()
    assert report["notes"] == 0
    assert report["skipped"] == {"linked": 2}
