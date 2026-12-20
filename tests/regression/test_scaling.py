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


def test_repeated_scan_keeps_fifty_thousand_entries(monkeypatch, lab):
    stamp = SimpleNamespace(
        st_ino=1, st_size=100, st_mtime_ns=1, st_ctime_ns=1, st_nlink=1
    )

    def files():
        for i in range(50000):
            yield f"wiki/Item{i}.md", stamp

    monkeypatch.setattr(search, "candidates", files)
    monkeypatch.setattr(search, "read", lambda path: "Vega lot Q" + Path(path).stem[4:])
    search._index.cache_clear()
    try:
        assert search.search("Q49999")[0]["path"] == "wiki/Item49999.md"
        assert not search.search("Vega lot Q50000")
        stats = search._index.cache_info()
        assert stats.hits == stats.misses == stats.files == 50000
        assert stats.bytes <= search.CACHE_BYTES
    finally:
        search._index.cache_clear()


def test_over_budget_notes_still_searchable(lab, monkeypatch):
    (lab / "wiki/One.md").write_bytes(HEADER + b"Vega F12")
    (lab / "wiki/Two.md").write_bytes(HEADER + b"Vega F15")
    monkeypatch.setattr(search, "CACHE_BYTES", 1100)
    for _ in range(2):
        assert len(search.search("Vega")) == 2
    assert search._index.cache_info().files == 1
    assert search._index.cache_info().hits == 1


def test_cache_changes_and_stable_order(lab):
    (lab / "wiki/Z.md").write_bytes(HEADER + b"Vega Q15")
    (lab / "wiki/A.md").write_bytes(HEADER + b"Vega Q15")
    assert [r["path"] for r in search.search("Q15")] == ["wiki/A.md", "wiki/Z.md"]
    (lab / "wiki/Z.md").write_bytes(HEADER + b"Vega Q160")
    assert [r["path"] for r in search.search("Q15")] == ["wiki/A.md"]
    assert search.search("Q160")[0]["path"] == "wiki/Z.md"
    assert search._index.cache_info().files == 2


def test_scoped_graph_reads_only_requested_source_and_targets(lab, monkeypatch):
    from aura_mind.engines import graph
    from aura_mind.mcp.server import aura_expand

    (lab / "projects/Card.md").write_bytes(
        HEADER + b"[[A]] [[B]] [[wiki/B]] [[Missing]]"
    )
    (lab / "wiki/A.md").write_bytes(HEADER + b"[[Card]]")
    (lab / "wiki/B.md").write_bytes(HEADER + b"One")
    (lab / "board/B.md").write_bytes(HEADER + b"Two")
    (lab / "board/Other.md").write_bytes(HEADER + b"[[Card]]")
    expected = [e for e in graph.graph() if e["source"] == "projects/Card.md"]
    monkeypatch.setattr(graph, "notes", lambda: pytest.fail("Unexpected vault scan"))
    assert aura_expand("projects/Card.md") == expected
    assert [e["target"] for e in expected] == ["wiki/A.md", None, "wiki/B.md", None]
    assert aura_expand("projects/Card.md", 1, 2) == expected[1:3]
    assert aura_expand("wiki/Unknown.md") == []
    (lab / "wiki/A.md").write_bytes(HEADER.replace(b"false", b"true") + b"[[Card]]")
    assert aura_expand("wiki/A.md") == []
    assert aura_expand("projects/Card.md")[0]["target"] is None
    with pytest.raises(ValueError):
        aura_expand("projects/Card.md", -1)


def test_graph_page_cap(lab):
    from aura_mind.mcp.server import aura_expand

    (lab / "wiki/Card.md").write_bytes(HEADER + b"[[Card]]\n" * 105)
    assert len(aura_expand(limit=500)) == 100
    assert len(aura_expand(offset=100)) == 5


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
