import json
import sys

import pytest

from aura_mind.cli.main import main
from aura_mind.engines.context import briefing
from aura_mind.engines.health import check
from aura_mind.engines.search import search
from aura_mind.safety.approvals import inspect
from aura_mind.safety.recovery import preview


def note(lab, path, text):
    (lab / path).write_text(
        f"---\nstatus: approved\nprivate: false\n---\n{text}", encoding="utf-8"
    )


def test_rank_limits_and_line_numbers(lab):
    note(lab, "wiki/A.md", "azure\n" * 11)
    note(lab, "wiki/B.md", "azure sail")
    assert search("azure sail", 1) == [
        {"path": "wiki/B.md", "line": 5, "excerpt": "azure sail", "matches": 2}
    ]
    assert len(search("azure sail")) == 5
    assert len(search("azure sail", 20)) == 10
    assert search("azure", 0) == []
    assert search("azure", -1) == []
    assert search("nonexistent") == []


def test_briefing_has_project_and_open_board_without_wiki(lab):
    note(lab, "wiki/Index.md", "Not project context")
    note(lab, "projects/One.md", "First decision")
    note(lab, "board/Requests.md", "- [ ] Review the drawing")
    result = briefing()
    assert "First decision" in result["text"]
    assert "Review the drawing" in result["text"]
    assert "Not project context" not in result["text"]
    assert result["truncated"] is False


@pytest.mark.parametrize("extra", [0, 1, 200])
def test_briefing_uses_a_utf8_byte_budget(lab, extra):
    path = "projects/One.md"
    prefix = f"{path}\n"
    body = "x" * (6000 - len(prefix) - 2) + "é" + "🌊" * extra
    note(lab, path, body)
    result = briefing()
    assert result["truncated"] is bool(extra)
    assert result["text"] == prefix + body[: 6000 - len(prefix) - 1]


def test_broken_link_is_reported_with_its_source(lab):
    note(lab, "wiki/A.md", "See [[B]]\nSee [[Missing]]")
    note(lab, "wiki/B.md", "Existing")
    assert check()["unresolved"] == [
        {"source": "wiki/A.md", "line": 6, "target": None, "link": "Missing"}
    ]


def test_cli_status_and_read_exit_codes(monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["aura", "status"])
    assert not main()
    status = json.loads(capsys.readouterr().out)
    assert status["writes"] is False
    assert status["vault"] == "synthetic lab"
    assert status["skills"] == 16
    errors = []
    for path in ("wiki/Private.md", "wiki/Absent.md"):
        monkeypatch.setattr(sys, "argv", ["aura", "read", path])
        with pytest.raises(SystemExit) as exc:
            main()
        assert exc.value.code == 2
        captured = capsys.readouterr()
        assert captured.out == ""
        errors.append(captured.err)
    assert errors[0] == errors[1]


def test_failed_retrieval_returns_nonzero(lab, monkeypatch, capsys):
    monkeypatch.setattr(sys, "argv", ["aura", "test"])
    assert main() == 1
    assert [r["passed"] for r in json.loads(capsys.readouterr().out)] == [
        False,
        False,
        False,
        True,
    ]


def test_preview_needs_selection_and_evidence():
    evidence = {"source": "1", "target": "2"}
    assert inspect(evidence, evidence, False, True) == "awaiting authorization"
    assert inspect({}, {}, True, True) == "stale or missing evidence"
    assert preview(None, "b", "b") == "manual review"
    assert preview("a", "b", "a") == "unchanged"


def test_long_question_can_use_note_title_with_strong_passage_support(lab):
    note(lab, "wiki/Memo.md", "Atlas delivery dock is Gate 5.\nAtlas delivery only.")
    note(lab, "wiki/Other.md", "Atlas delivery dock is Gate 4.")
    hits = search("Atlas delivery dock assigned dispatch reference memo")
    assert [(h["path"], h["line"], h["matches"]) for h in hits] == [
        ("wiki/Memo.md", 5, 3)
    ]
    assert search("memo") == []
    assert search("Atlas memo missing budget catering") == []
