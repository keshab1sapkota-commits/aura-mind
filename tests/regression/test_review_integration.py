"""Synthetic integration checks for the independent review examples."""

import hashlib
import importlib
import json
import sqlite3
import sys
from pathlib import Path

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from aura_mind import team
from aura_mind.cli.main import main
from aura_mind.core import privacy
from aura_mind.core.redact import redact
from aura_mind.core.vault import metadata, read
from aura_mind.engines.collaboration import requests
from aura_mind.engines.context import briefing
from aura_mind.engines.graph import graph
from aura_mind.engines.health import check
from aura_mind.engines.search import search
from aura_mind.mcp import identity

PROJECT = "studio/projects/Lamp One.md"
GUIDE = "wiki/tools/Guide (2.1).md"


def write(base, name, body):
    p = base / name
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(body, encoding="utf-8")
    return p


@pytest.fixture
def workspace(tmp_path, monkeypatch):
    folder = tmp_path / "Fictional studio"
    write(
        folder,
        PROJECT,
        "---\ntype: project\nlast_agent: Codex\nstatus: active\nupdated: 2026-03-03\n---\n# Lamp One\n## Handoff\nNext print the proof\n## Decisions\nUse blue light\nUse amber light. Replaces blue.\n",
    )
    write(
        folder,
        GUIDE,
        "# Decision Log\n[[Lamp One.md|light]]\n![[image.png]]\n`[[Inline]]`\n~~~\n[[Block]]\n~~~\n## Colours\nThe red channel is always bright.\n東京の照明計画\n",
    )
    write(
        folder,
        "Agent Board.md",
        "## For Claude Code\n- [ ] 2026-05-01 Codex: Review [[Lamp One]]\n- [x] Already done",
    )
    for path in [
        "me/Diary.md",
        "daily/1.md",
        "wiki/private/Secret.md",
        "Things to Approve/Offer.md",
        "archive/Plan.md",
        "raw/Source.md",
    ]:
        write(folder, path, "Sentinel")
    for i, props in enumerate(
        [
            "status: pending",
            "private: true",
            "Private: true\nprivate: false",
            "status: rejected",
            "private: null",
            "type: personal",
        ]
    ):
        write(folder, f"wiki/Hidden{i}.md", f"---\n{props}\n---\nSentinel")
    monkeypatch.setattr(privacy, "LAB", folder)
    monkeypatch.setattr(privacy, "_profile", None)
    privacy.select_vault(folder)
    return folder


def test_representative_vault(workspace):
    assert check()["notes"] == 3
    assert not search("Sentinel")
    assert search("Lamp light")[0]["excerpt"].startswith("Use amber")
    assert search("colours red")[0]["excerpt"].startswith("The red")
    assert search("照明")[0]["path"] == GUIDE
    assert search("who worked on Lamp last")[0]["metadata"]["last_agent"] == "Codex"
    assert metadata(PROJECT)["updated"] == "2026-03-03"
    assert requests("claude-code")[0]["sender"] == "Codex"
    assert "Next print" in briefing("Lamp One")["text"]
    assert [r["target"] for r in graph(path=GUIDE)] == [PROJECT]
    assert len(graph(target=PROJECT)) == 2
    for name in (
        "wiki/../me/Diary.md",
        "me/Diary.md",
        "wiki/./tools/Guide (2.1).md",
        "wiki/private/Secret.md",
        "wiki/Hidden1.md",
        "wiki/Hidden1.md:stream.md",
        "wiki/CON.md",
        "wiki/Hidden0.md",
    ):
        assert read(name) is None


def test_search_visibility(workspace, monkeypatch, capsys):
    write(workspace, "wiki/Tip.md", "A clear rule " + ("x" * 350) + " extra")
    assert search("clear rule")[0]["truncated"]
    write(workspace, "wiki/Bad.md", "---\nstatus: !!bool nope\n---\nmissing")
    assert not check()["ok"]
    monkeypatch.setattr(
        sys, "argv", ["aura", "--vault", str(workspace), "search", "missing"]
    )
    main()
    assert json.loads(capsys.readouterr().out)[-1]["incomplete"]
    monkeypatch.setattr(
        sys, "argv", ["aura", "--vault", str(workspace / "missing"), "status"]
    )
    with pytest.raises(SystemExit):
        main()


@pytest.mark.parametrize(
    "text",
    [
        "Passwort: Example123",
        "पासवर्ड: Example123",
        "Login demo / Example123",
        "https://user:Example123@invalid.example",
        "ghp_" + "Example123" * 3,
        "sk-" + "Example123" * 3,
        "xoxb-" + "Example123" * 2,
        "AKIA" + "Example123" * 2,
    ],
)
def test_mask_before_retrieval_and_storage(text, monkeypatch, tmp_path):
    monkeypatch.setattr(team, "ROOT", tmp_path)
    assert "Example123" not in redact(text)
    with pytest.raises(ValueError, match="sensitive"):
        team.Room("paper").propose(0, "Lee", text, "demo")
    assert redact("The secret is good lighting.") == "The secret is good lighting."
    assert "Safe clause" in redact("Passwort: Example123; Safe clause")


def test_unrelated_task_and_source_change(workspace, tmp_path, monkeypatch):
    monkeypatch.setattr(team, "ROOT", tmp_path / "room")
    room = team.Room("proof", actor="operator", channel="cli")
    assert room.snapshot()["exists"] is False
    assert not room.path.exists()
    room.propose(0, "operator", "Use amber", PROJECT)
    view = room.review(1)
    room.assign(1, "A", "operator", "operator", "Sort cards")
    room.complete(2, "A", "operator", "Sorted")
    assert room.review(1)["digest"] == view["digest"]
    with pytest.raises(PermissionError):
        team.Room("proof").decide(1, view["digest"], "approve 1")
    room.decide(1, view["digest"], "approve 1")
    room.propose(4, "operator", "Do not use amber", PROJECT)
    assert room.review(5)["conflicts"] == [1]
    with pytest.raises(team.Conflict):
        room.decide(5, room.review(5)["digest"], "approve 5")
    write(workspace, PROJECT, "changed")
    assert room.review(5)["stale"]


def test_pinned_host(tmp_path, monkeypatch):
    binary = write(tmp_path, "desktop.exe", "test host")
    rules = write(
        tmp_path,
        "clients.json",
        json.dumps(
            {
                "antigravity": {
                    "path": str(binary),
                    "sha256": hashlib.sha256(binary.read_bytes()).hexdigest(),
                }
            }
        ),
    )
    monkeypatch.setenv("AURA_CLIENT_PINS", str(rules))
    assert identity._client_for_image(binary) == "antigravity"
    binary.write_bytes(b"updated")
    assert identity._client_for_image(binary) is None


def test_native_plugin_and_team(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(Path(__file__).resolve().parents[2] / "installer"))
    lab = importlib.import_module("lab")
    session = importlib.import_module("session")
    for agent in lab.HOSTS:
        work = tmp_path / agent
        lab.stage(agent, work)
        profile = tmp_path / "fictional studio.yaml"
        lab.configure(work, tmp_path / "server", "demo", profile)
        assert session.config(work)["args"] == [
            "--team",
            "demo",
            "--profile",
            str(profile),
        ]
    assert (work / lab.HOSTS["antigravity"][1] / "plugin.json").exists()
    assert not session.allowed_call("mcp tool team_propose", False)
    assert not session.allowed_call("mcp tool team_decide", True)
    with pytest.raises(ValueError):
        session.team_args("../elsewhere")


@pytest.mark.asyncio
async def test_real_transport(workspace):
    cmd = StdioServerParameters(
        command=sys.executable,
        args=[
            "-c",
            "from aura_mind.mcp.server import main;main()",
            "--vault",
            str(workspace),
        ],
    )
    async with stdio_client(cmd) as streams:
        async with ClientSession(*streams) as client:
            info = await client.initialize()
            assert info.serverInfo.version == "0.1.1"
            assert all(
                t.annotations.readOnlyHint for t in (await client.list_tools()).tools
            )
            for args in ({"projct": "Lamp"}, {"limit": False}, {"limit": 0}):
                assert (
                    await client.call_tool("aura_search", {"query": "Lamp", **args})
                ).isError
            out = await client.call_tool("aura_read", {"path": PROJECT})
            assert json.loads(out.content[0].text)["metadata"]["status"] == "active"
            assert "amber" in str(
                (await client.call_tool("aura_search", {"query": "Lamp light"})).content
            )


def test_snapshot_hints_are_never_note_content(workspace, tmp_path):
    from aura_mind.core.qmd import hints

    path = tmp_path / "snapshot.sqlite"
    db = sqlite3.connect(path)
    try:
        db.executescript(
            "create table store_collections(name,path);create table documents(id,collection,path,active);create virtual table documents_fts using fts5(body);"
        )
        db.execute(
            "insert into store_collections values('wiki',?)", (str(workspace / "wiki"),)
        )
        db.execute("insert into documents values(1,'wiki','Hidden1.md',1)")
        db.execute("insert into documents_fts values('sentinel')")
        db.commit()
    finally:
        db.close()
    privacy.select_vault(workspace, path)
    assert hints(privacy.active_profile(), "sentinel")
    assert not search("sentinel")


def test_profile_alias_and_fail_closed(workspace, tmp_path, monkeypatch, capsys):
    write(workspace, "wiki/Map.md", "शहर काठमाडौं")
    profile = write(
        tmp_path,
        "fixture.yaml",
        f"root: {workspace.as_posix()}\naliases:\n  city: शहर\n",
    )
    monkeypatch.setattr(
        sys, "argv", ["aura", "--profile", str(profile), "search", "city"]
    )
    main()
    assert json.loads(capsys.readouterr().out)[0]["path"] == "wiki/Map.md"
    profile.write_text("root: bad\nroot: worse\n")
    with pytest.raises(SystemExit):
        main()


def test_bad_root_and_unsupported_link(workspace, monkeypatch):
    from aura_mind.mcp.server import aura_read

    assert json.loads(aura_read("me/Diary.md")) == json.loads(
        aura_read("wiki/missing.md")
    )
    write(workspace, "wiki/Broken.md", "[[Unknown]]")
    assert not check()["ok"]
    assert check()["unresolved_count"] == 1


def test_invalidated_cache_after_restriction(workspace):
    assert search("amber")
    write(workspace, PROJECT, "---\nPrivate: true\n---\nUse amber light.")
    assert not search("amber")
    assert not read(PROJECT)
    assert metadata(PROJECT) == {}


def test_heading_in_other_project_is_not_global_scope(lab):
    write(
        lab,
        "projects/One.md",
        "---\nstatus: approved\nprivate: false\n---\n# Decision Log",
    )
    write(
        lab,
        "wiki/Harbor.md",
        "---\nstatus: approved\nprivate: false\n---\nHarbor palette is amber.",
    )
    assert any(
        hit["path"] == "wiki/Harbor.md" for hit in search("Harbor palette decision")
    )


def test_team_identity_and_evidence(tmp_path, monkeypatch):
    monkeypatch.setattr(team, "ROOT", tmp_path)
    room = team.Room("paper", actor="operator", channel="cli")
    room.assign(0, "P1", "operator", "Claude Code", "Inspect cover\nThen check pages")
    assert room.snapshot("claude-code")["open"][0]["id"] == "P1"
    team.Room("paper", actor="claude-code", channel="mcp").complete(
        1, "P1", "Claude Code", "Done"
    )
    with pytest.raises(ValueError):
        room.propose(2, "operator", "Lumen uses 24 fps", "wiki/Missing.md")
    room.propose(2, "operator", "Lumen uses 24 fps", "task:P1")
    assert (
        room.propose(3, "operator", "LUMEN uses 24 fps", "task:P1")["duplicate_of"] == 3
    )
    assert room.review(3)["source_status"] == "verified"
    room.decide(3, room.review(3)["digest"], "approve 3")
    room.propose(4, "operator", "Lumen uses 60 fps", "task:P1")
    assert room.review(5)["conflicts"] == [3]
    assert room.snapshot()["revision"] == 5


def test_reference_material():
    from aura_mind.engines.analysis import Workflow
    from aura_mind.mcp.server import schema, template

    assert (
        schema("workflow")["properties"] == Workflow.model_json_schema()["properties"]
    )
    assert "private: true" in template("handoff")
    with pytest.raises(ValueError):
        template("../secret")


def test_checkpoint_interruption(tmp_path, monkeypatch):
    monkeypatch.setattr(team, "ROOT", tmp_path)
    room = team.Room("paper")
    room.handoff(0, "Lee", "Print", "Inspect", "Hold", "Memo")
    with monkeypatch.context() as patch:

        def fail(fd):
            raise OSError("interrupted")

        patch.setattr(team.os, "fsync", fail)
        with pytest.raises(OSError):
            room.checkpoint("one")
    assert room.checkpoint("one")["revision"] == 1


def test_modified_approved_proposal_detected(tmp_path, monkeypatch):
    monkeypatch.setattr(team, "ROOT", tmp_path)
    room = team.Room("paper", actor="operator", channel="cli")
    room.propose(0, "operator", "Print Indigo", "Memo")
    room.decide(1, room.review(1)["digest"], "approve 1")
    db = sqlite3.connect(room.path)
    try:
        db.execute(
            "UPDATE events SET payload=replace(payload,'Indigo','Orange') WHERE rev=1"
        )
        db.commit()
    finally:
        db.close()
    with pytest.raises(team.Conflict):
        room.search("Orange")
