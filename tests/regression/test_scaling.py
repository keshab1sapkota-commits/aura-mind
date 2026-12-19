import json
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest

from aura_mind import team
from aura_mind.cli.main import main
from aura_mind.core.privacy import CHUNK_BYTES, MAX_BYTES
from aura_mind.core.vault import read, read_page
from aura_mind.engines import search
from aura_mind.engines.health import check
from aura_mind.mcp.server import TeamServer, aura_read

HEADER = b"---\nstatus: approved\nprivate: false\n---\n"


def test_repeated_scan_keeps_ten_thousand_entries(monkeypatch):
    stamp = SimpleNamespace(
        st_ino=1, st_size=100, st_mtime_ns=1, st_ctime_ns=1, st_nlink=1
    )
    paths = [(f"wiki/Item{i}.md", Path(f"Item{i}.md"), stamp) for i in range(10000)]
    monkeypatch.setattr(search, "candidates", lambda skipped: iter(paths))
    monkeypatch.setattr(search, "read", lambda path: "Vega lot Q" + Path(path).stem[4:])
    search._index.cache_clear()
    try:
        assert search.search("Q9999")[0]["path"] == "wiki/Item9999.md"
        assert not search.search("Vega lot Q10000")
        assert search._index.cache_info().hits == 10000
        # Overflow must not evict already admitted entries.
        list(search._entry((search.CACHE_FILES, paths[-1]))[2])
        assert search._index.cache_info().misses == 10000
    finally:
        search._index.cache_clear()


def test_identifier_gate_and_unicode(lab):
    note = "wiki/नमूना Café 🧭.md"
    (lab / note).write_bytes(
        HEADER + "Vega lot Q03777 Prüfung दायाँ ढोका 🧭\nVega lot Q037770".encode()
    )
    assert read(note)
    for query in ["🧭", "दायाँ", "ढोका", "pru\u0308fung", "Vega lot q03777"]:
        hits = search.search(query)
        assert [(h["path"], h["line"]) for h in hits] == [(note, 5)]
    for query in ["Vega lot Q99999", "Vega lot Q0377", "Vega lot 🐋"]:
        assert not search.search(query)
    assert check()["notes"] == 1


@pytest.mark.parametrize("extra", ["\r\n", "🧭"])
def test_stream_boundary_and_tail(lab, extra, monkeypatch, capsys):
    name = "wiki/Manual.md"
    raw = (
        HEADER.ljust(CHUNK_BYTES - 1, b"x")
        + extra.encode()
        + b"y" * 60000
        + b"\nMarker M88"
    )
    (lab / name).write_bytes(raw)
    expected = "\n" * 4 + raw[len(HEADER) :].decode().replace("\r\n", "\n")
    assert read(name) == expected
    seen = ""
    while True:
        page = read_page(name, len(seen))
        assert len(page["text"]) <= 4096
        seen += page["text"]
        if page["next_offset"] is None:
            break
        assert page["next_offset"] == len(seen)
    assert seen == expected
    assert search.search("M88")[0]["excerpt"] == "Marker M88"
    tail = json.loads(aura_read(name, -10))
    assert tail["text"] == "Marker M88" and tail["next_offset"] is None
    monkeypatch.setattr(sys, "argv", ["aura", "read", name, "--offset", "-10"])
    main()
    assert json.loads(capsys.readouterr().out) == tail


def test_window_fails_closed(lab):
    name = "wiki/Document.md"
    p = lab / name
    p.write_bytes(HEADER.ljust(MAX_BYTES, b"z"))
    assert read_page(name, -5)["text"] == "zzzzz"
    for content in [
        HEADER.ljust(MAX_BYTES + 1),
        HEADER.ljust(75000) + b"\xff",
        HEADER.replace(b"false", b"true").ljust(80000),
        b"---\n#" + b"x" * 65536 + b"\nprivate: false\nstatus: approved\n---\nleak",
    ]:
        p.write_bytes(content)
        assert read_page(name, 0, 10) is None and read_page(name, -10) is None
    for offset, limit in [(-4097, 1), (0, 4097), (0, 0)]:
        with pytest.raises(ValueError):
            read_page(name, offset, limit)


@pytest.mark.asyncio
async def test_mcp_snapshot_default_and_explicit_history(tmp_path, monkeypatch):
    monkeypatch.setattr(team, "ROOT", tmp_path)
    room = team.Room("history")
    for i in range(60):
        room.handoff(i, "Lee", f"Inspection {i} " + "x" * 90, "Pack", "B72", "E73")
    for j in range(8):
        room.assign(60 + j, f"R{j}", "Lee", "Ari", "Check")
    server = TeamServer("test")
    server.tool(name="team_snapshot")(room.snapshot)

    async def snapshot(args):
        result = await server.call_tool("team_snapshot", args)
        if isinstance(result, tuple):
            result = result[0]
        return json.loads(result[0].text)

    for args in [{}, {"budget": 512}]:
        view = await snapshot(args)
        assert view["truncated"] and view["open_count"] == 8
        assert view["handoff"]["blocker"] == "B72"
        assert "Inspection 59" in view["handoff"]["completed"][-1]
    assert len((await snapshot({"budget": None}))["handoff"]["completed"]) == 60


@pytest.mark.parametrize("separator", ["-", "/", "_", ""])
def test_id_is_not_reconstructed_from_two_different_codes(lab, separator):
    (lab / "wiki/Code.md").write_bytes(
        HEADER + f"Vega lot Q{separator}17 shelf R{separator}83".encode()
    )
    assert search.search(f"Vega lot Q{separator}17")
    assert not search.search(f"Vega lot Q{separator}83")
    assert not search.search("Vega lot 12345")
