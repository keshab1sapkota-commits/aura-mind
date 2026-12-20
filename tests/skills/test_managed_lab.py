"""Exercise release selection without downloading packages or invoking AI clients."""

import importlib
from pathlib import Path

import pytest


@pytest.fixture
def lab(monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "installer"))
    module = importlib.import_module("lab")
    monkeypatch.setattr(module, "commit_for", lambda ref: ref)

    def build(root, commit):
        name = f"{len(list(root.iterdir())):012x}"
        (root / name).mkdir()
        if commit == "f" * 40:
            raise RuntimeError("Probe failed")
        return {"commit": commit, "location": str(root), "id": name}

    monkeypatch.setattr(module, "build", build)
    return module


def test_switch_repair_rollback(lab, tmp_path):
    a, b = "a" * 40, "b" * 40
    base = tmp_path / "Lab é"
    first = lab.manage(base, "install", a)
    with pytest.raises(ValueError, match="No previous"):
        lab.manage(base, "rollback")
    with pytest.raises(RuntimeError, match="Probe failed"):
        lab.manage(base, "update", "f" * 40)
    assert lab.manage(base, "status") == first
    second = lab.manage(base, "update", b)
    assert second["previous"] == a
    assert Path(first["release"]).is_dir()
    assert lab.manage(base, "update", b)["previous"] == a
    moved = tmp_path / "Moved नेपाल"
    assert base.resolve().parent == moved.resolve().parent == tmp_path.resolve()
    assert not moved.exists()
    base.rename(moved)
    repaired = lab.manage(moved, "status")
    assert repaired["commit"] == b and moved in Path(repaired["release"]).parents
    assert lab.manage(moved, "status") == repaired
    assert lab.manage(moved, "rollback")["commit"] == a
    assert lab.manage(moved, "rollback")["commit"] == b


def test_uninstall_preserves_other_tools_and_archives(lab, tmp_path):
    other = tmp_path / "tools.json"
    other.write_bytes(b"untouched")
    first = lab.manage(tmp_path, "install", "a" * 40)
    with pytest.raises(FileExistsError):
        lab.manage(tmp_path, "install", "b" * 40)
    archive = Path(lab.manage(tmp_path, "uninstall")["archived"])
    assert (archive / first["id"]).is_dir()
    assert not Path(first["release"]).exists()
    assert other.read_bytes() == b"untouched"
    with pytest.raises(FileNotFoundError):
        lab.manage(tmp_path, "status")


def test_decline_foreign_directory(lab, tmp_path):
    path = tmp_path / lab.NAME
    path.mkdir()
    (path / "owner").write_text("different")
    for action in ("uninstall", "repair", "update", "rollback"):
        with pytest.raises(ValueError, match="Unrecognized"):
            lab.manage(tmp_path, action)
    assert (path / "owner").read_text() == "different"
