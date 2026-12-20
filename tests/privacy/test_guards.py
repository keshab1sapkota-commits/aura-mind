import stat
from base64 import urlsafe_b64encode
from hashlib import sha256
from pathlib import Path
from types import SimpleNamespace

import pytest

from aura_mind.core import privacy
from aura_mind.core.vault import notes, read
from aura_mind.engines.health import check

NOTE = b"---\nstatus: approved\nprivate: false\n---\nExample"


@pytest.mark.parametrize(
    "properties",
    [
        "status: approved",
        "private: false",
        "status: approved\nprivate: null",
        "status: approved\nprivate: 0",
        'status: approved\nprivate: "false"',
        "status: draft\nprivate: false",
        "status: rejected\nprivate: false",
        "- private\n- status",
        "plain text",
    ],
)
def test_requires_explicit_access(lab, properties):
    (lab / "wiki/Example.md").write_text(
        f"---\n{properties}\n---\nExample", encoding="utf-8"
    )
    assert read("wiki/Example.md") is None
    assert list(notes()) == []


@pytest.mark.parametrize(
    "name",
    [
        "wiki/Bad.name.md",
        "wiki/Don't.md",
        "wiki/Name\u202e.md",
        "wiki/Visible\u200b.md",
        "wiki/Child/Example.md",
        "wiki/../projects/Example.md",
        "other/Example.md",
        "me/Example.md",
        "daily/Example.md",
        "board/Example.txt",
    ],
)
def test_disallowed_paths_even_if_file_exists(lab, name):
    path = lab / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(NOTE)
    assert read(name) is None


@pytest.mark.parametrize("part", [".", "wiki", "wiki/Example.md"])
@pytest.mark.parametrize("kind", ["symlink", "reparse"])
def test_blocks_each_linked_component(lab, monkeypatch, part, kind):
    # Simulate both OS attributes even where symlink creation requires privileges.
    (lab / "wiki/Example.md").write_bytes(NOTE)
    original = Path.lstat

    def inspect(path):
        actual = original(path)
        if path != lab / part:
            return actual
        return SimpleNamespace(
            st_mode=stat.S_IFLNK if kind == "symlink" else actual.st_mode,
            st_file_attributes=1024 if kind == "reparse" else 0,
            st_nlink=1,
            st_size=len(NOTE),
        )

    monkeypatch.setattr(Path, "lstat", inspect)
    assert read("wiki/Example.md") is None
    assert list(notes()) == []
    assert check()["skipped"].get("linked", 0) > 0


def test_resolved_path_must_stay_inside_lab(lab, monkeypatch):
    example = lab / "wiki/Example.md"
    example.write_bytes(NOTE)
    if privacy.os.name == "nt":

        def outside(handle, buffer, size, flags):
            buffer.value = str(lab.parent / "Example.md")
            return len(buffer.value)

        monkeypatch.setattr(privacy, "_final_path", outside)
    else:
        resolve = Path.resolve
        monkeypatch.setattr(
            Path,
            "resolve",
            lambda path: lab.parent if path == example else resolve(path),
        )
    assert read("wiki/Example.md") is None


def test_missing_file_and_non_file_do_not_break_scan(lab):
    (lab / "wiki/Example.md").mkdir()
    (lab / "board/Open.md").write_bytes(NOTE)
    assert read("wiki/Example.md") is None
    assert read("wiki/Missing.md") is None
    assert list(dict(notes())) == ["board/Open.md"]


def test_windows_newlines_bom_and_source_line_numbers(lab):
    (lab / "wiki/Example.md").write_bytes(
        b"\xef\xbb\xbf" + NOTE.replace(b"\n", b"\r\n")
    )
    assert read("wiki/Example.md") == "\n\n\n\nExample"


@pytest.mark.parametrize(
    "record", ["valid", "missing", "other_path", "other_hash", "wrong_mode"]
)
def test_only_exact_wheel_samples_can_be_hardlinked(lab, monkeypatch, record):
    packaged = lab / "lab"
    (packaged / "wiki").mkdir(parents=True)
    source = lab / "Cache.md"
    source.write_bytes(NOTE)
    sample = packaged / "wiki/Example.md"
    sample.hardlink_to(source)
    monkeypatch.setattr(privacy, "DATA", lab)
    monkeypatch.setattr(privacy, "LAB", packaged)
    value = urlsafe_b64encode(sha256(NOTE).digest()).decode().rstrip("=")
    entry = SimpleNamespace(
        locate=lambda: source if record == "other_path" else sample,
        hash=SimpleNamespace(
            mode="sha1" if record == "wrong_mode" else "sha256",
            value="incorrect" if record == "other_hash" else value,
        ),
    )
    monkeypatch.setattr(
        privacy, "files", lambda _: [] if record == "missing" else [entry]
    )
    result = read("wiki/Example.md")
    if record == "valid":
        assert result.strip() == "Example"
    else:
        assert result is None


def test_swapped_file_is_rejected(lab, monkeypatch):
    first = lab / "wiki/First.md"
    second = lab / "wiki/Second.md"
    first.write_bytes(NOTE)
    second.write_bytes(NOTE)
    original = Path.open

    def swapped(path, *args, **kwargs):
        return original(second if path == first else path, *args, **kwargs)

    monkeypatch.setattr(Path, "open", swapped)
    assert read("wiki/First.md") is None
