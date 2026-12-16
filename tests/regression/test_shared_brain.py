import os

import pytest

from aura_mind.core.vault import read
from aura_mind.engines.collaboration import requests
from aura_mind.engines.context import briefing
from aura_mind.engines.memory import compare
from aura_mind.engines.search import search


def put(lab, name, text, extra=""):
    path = lab / name
    path.write_text(
        f"---\nstatus: approved\nprivate: false\n{extra}---\n{text}", encoding="utf-8"
    )
    return path


def test_current_and_relevant(lab):
    put(lab, "projects/Atlas.md", "Atlas project owner is Jess. See [[Zephyr Brief]].")
    put(lab, "projects/Zephyr Brief.md", "Zephyr project owner is Bo.")
    put(
        lab,
        "projects/Old.md",
        "Zephyr approved finish was green.",
        "superseded_by: '[[New]]'\n",
    )
    put(lab, "projects/New.md", "Zephyr approved finish is gold.")
    assert "Bo." in search("Who's responsible for Zephyr?")[0]["excerpt"]
    assert "Bo." in search("Zephyr project owner")[0]["excerpt"]
    assert search("What is the Zephyr catering budget?") == []
    assert read("projects/Old.md") is None
    assert "green" not in str(search("Zephyr approved finish"))
    assert "green" not in briefing()["text"]


def test_assignment_and_focus(lab):
    put(
        lab,
        "board/B.md",
        "## For Ada from Bea\n  - [ ] Review [[Zen]]\n- [x] Done\n## Other\n- [ ] Unassigned",
    )
    put(lab, "projects/A.md", "a" * 12000)
    put(lab, "projects/Zen Handoff.md", "Next proof Z8\n" + "b" * 9000)
    put(lab, "projects/Zen Decision.md", "Select silver")
    rows = requests()
    assert len(rows) == 2
    assert rows[0]["receiver"] == "Ada" and rows[0]["sender"] == "Bea"
    assert rows[0]["line"] == 6 and rows[1]["receiver"] is None
    assert requests("ada") == rows[:1]
    result = briefing()
    for phrase in ("Review [[Zen]]", "Next proof Z8", "Select silver"):
        assert phrase in result["text"]
    assert result["truncated"] and len(result["text"].encode()) <= 6000
    assert "projects/A.md" not in briefing("Zen")["text"]


def test_new_files_and_access_changes(lab):
    p = put(lab, "wiki/Start.md", "apricot")
    assert search("apricot")
    old = p.stat()
    p.write_text(p.read_text().replace("false", "true "), encoding="utf-8")
    os.utime(p, ns=(old.st_atime_ns, old.st_mtime_ns))
    assert not search("apricot")
    put(lab, "wiki/Later.md", "apricot")
    assert [r["path"] for r in search("apricot")] == ["wiki/Later.md"]


@pytest.mark.parametrize(
    "a,b",
    [
        ("with", "without"),
        ("before", "after"),
        ("can", "can't"),
        ("Enable", "Disable"),
        ("color", "monochrome"),
        ("allow", "forbid"),
        ("include", "exclude"),
        ("public", "private"),
    ],
)
def test_opposites(a, b):
    assert compare(f"Proof {a} printing", f"Proof {b} printing") == "review meaning"


def test_held_out_questions(lab):
    put(lab, "projects/Lantern.md", "Lantern project owner is Tess.")
    put(lab, "projects/Dawn.md", "Dawn project owner is Raj.")
    assert "Tess" in search("Who's in charge of Lantern?")[0]["excerpt"]
    assert search("Lantern budget") == []
    assert search("Who owns Skylark?") == []
