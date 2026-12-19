import json

import pytest

from aura_mind import team


@pytest.fixture
def room(tmp_path, monkeypatch):
    monkeypatch.setattr(team, "ROOT", tmp_path / "lab")
    return team.Room("demo")


def approve(room, n):
    room.decide(n, room.review(n)["digest"], f"approve {n}")


def test_replacement_is_explicit_reviewed_and_preserves_history(room):
    room.propose(0, "Lee", "Print orange", "Memo")
    approve(room, 1)
    room.propose(2, "Lee", "Print blue", "Signoff", supersedes=1)
    assert room.search("orange")
    assert room.review(3)["replaces"]["claim"] == "Print orange"
    room.propose(3, "Bea", "Print green", "Other", supersedes=1)
    approve(room, 3)
    assert not room.search("orange")
    assert room.search("blue")[0]["supersedes"] == 1
    assert room.search("orange", history=True)[0]["superseded_by"] == 3
    with pytest.raises(team.Conflict):
        approve(room, 4)
    with pytest.raises(ValueError):
        room.propose(5, "Lee", "Yellow", "P", supersedes=1)


def test_equivalent_proposals_but_not_meaning_changes(room):
    room.propose(0, "Lee", "Each Orbit manual needs 12 pages.", "A")
    for claim in (
        "Each Orbit manual needs 12 pages.",
        "The Orbit project requires 12 pages per manual.",
    ):
        response = room.propose(1, "Bo", claim, "A")
        assert response["duplicate_of"] == 1
    assert room.pending() == [1]
    for claim in (
        "Each Orbit manual needs 13 pages.",
        "Each Orbit manual does not need 12 pages.",
        "Each Orbit manual needs 12 sheets.",
        "Each Nova manual needs 12 pages.",
    ):
        room.propose(room.snapshot()["revision"], "Lee", claim, "A")
    assert len(room.pending()) == 5
    approve(room, 1)
    assert (
        room.propose(6, "Lee", "Each Orbit manual needs 12 pages.", "A")["duplicate_of"]
        == 1
    )


def test_rank_limits_and_page_boundaries(room):
    for i in range(14):
        room.propose(i * 2, "Lee", f"Batch X{i} needs {i + 1} pages", "record")
        approve(room, i * 2 + 1)
    first = room.search("pages")
    second = room.search("pages", offset=10)
    assert len(first) == 10 and len(second) == 4
    assert len({r["proposal"] for r in first + second}) == 14
    assert room.search("batch X1 pages", limit=1)[0]["proposal"] == 3
    assert not room.search("batch X888 pages")
    with pytest.raises(ValueError):
        room.search("pages", limit=1000)
    with pytest.raises(ValueError):
        room.search("pages", offset=-1)


def test_context_priorities(room):
    room.assign(0, "ABC", "Lee", "Bo", "Review swatch")
    for i in range(30):
        room.handoff(
            i + 1,
            "Lee",
            f"Inspection {i} complete " + "x" * 80,
            "Proof",
            "Waiting",
            "S",
        )
    state = room.snapshot(budget=512)
    assert (
        len(json.dumps(state, ensure_ascii=False, separators=(",", ":")).encode())
        <= 512
    )
    assert state["open"][0]["id"] == "ABC"
    assert "Inspection 29" in state["handoff"]["completed"][-1]
    assert state["truncated"]
    assert len(room.snapshot()["handoff"]["completed"]) == 30


def test_checkpoint_and_fork(room):
    room.assign(0, "A", "Lee", "Bo", "Inspect")
    room.checkpoint("first")
    room.complete(1, "A", "Bo", "done")
    room.restore("first", "recovered")
    assert team.Room("recovered").snapshot()["open"][0]["id"] == "A"
    assert room.snapshot()["revision"] == 2
    for target in ("demo", "recovered", "../bad"):
        with pytest.raises((ValueError, FileExistsError)):
            room.restore("first", target)
    with pytest.raises(FileExistsError):
        room.checkpoint("first")
    assert room.snapshot()["closed"][0]["reply"] == "done"


def test_damaged_checkpoint_does_not_create_room(room):
    room.propose(0, "Lee", "ink", "paper")
    filename = room.checkpoint("original")["checkpoint"]
    path = team.ROOT / filename
    data = json.loads(path.read_text())
    data["data"]["events"] = []
    path.write_text(json.dumps(data))
    with pytest.raises(ValueError):
        room.restore("original", "copy")
    assert not team.Room("copy").path.exists()
    assert room.pending() == [1]


def test_duplicate_checks_preserve_roles(room):
    room.propose(0, "Lee", "Each designer team needs 2 assistants.", "source")
    room.propose(1, "Lee", "Each team designer needs 2 assistants.", "source")
    assert room.pending() == [1, 2]


def test_checkpoint_retains_approvals_and_pending(room):
    room.propose(0, "Lee", "send the proof", "a")
    approve(room, 1)
    room.propose(2, "Lee", "hold the proof", "b", supersedes=1)
    room.checkpoint("pending")
    room.restore("pending", "copy")
    other = team.Room("copy")
    assert other.pending() == [3]
    with pytest.raises(team.Conflict):
        other.decide(3, room.review(3)["digest"], "approve 3")
    approve(other, 3)
    assert other.search("hold") and not room.search("hold")


def test_budget_overflow_signals_omitted_tasks(room):
    for n in range(20):
        room.assign(n, f"T{n}", "Lee", "Bo", "Proof")
    state = room.snapshot(budget=256)
    assert len(state["open"]) < state["open_count"] == 20
    assert state["truncated"]
