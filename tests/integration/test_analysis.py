import asyncio
import json
import subprocess
import sys

import pytest
from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

from aura_mind.engines.analysis import analyze

CASES = {
    "challenge": (
        {
            "arguments": [
                {"id": "A", "side": "against", "priority": 1, "strength": 5},
                {"id": "B", "side": "against", "priority": 4, "strength": 3},
            ]
        },
        {"against": ["B", "A"]},
    ),
    "compress": (
        {
            "entries": [
                {"id": "A", "event": "purchase", "amount": 42},
                {"id": "B", "event": "purchase", "amount": 42},
                {"id": "C", "event": "tax", "amount": 8},
            ]
        },
        {"known_total": 50, "sources": {"purchase": ["A", "B"], "tax": ["C"]}},
    ),
    "ingest": (
        {
            "source": "report",
            "version": "2",
            "pages": 4,
            "read_pages": [1, 2, 3],
            "items": [
                {"id": "old", "kind": "repeat", "page": 1},
                {"id": "update", "kind": "revised", "page": 2},
                {"id": "order", "kind": "task", "page": 3},
            ],
        },
        {"proposals": ["update"], "tasks": ["order"], "unread_pages": [4]},
    ),
    "learn": (
        {
            "days": 5,
            "observations": [
                {"event": "A", "day": 1, "outcome": "failure"},
                {"event": "A", "day": 2, "outcome": "failure"},
                {"event": "B", "day": 3, "outcome": "failure"},
                {"event": "C", "day": 5, "outcome": "success"},
            ],
        },
        {"failures": ["A", "B"], "successes": ["C"], "missing_days": [4]},
    ),
    "research": (
        {
            "claims": [
                {"id": "A", "kind": "primary", "value": "90"},
                {"id": "B", "kind": "primary", "value": "100", "replaces": "A"},
                {"id": "C", "kind": "copy", "value": "100"},
                {"id": "D", "kind": "primary", "value": "100"},
                {"id": "E", "kind": "speculation", "value": "110"},
            ]
        },
        {"support": {"100": ["B", "D"]}, "obsolete": ["A"], "excluded": ["C", "E"]},
    ),
    "workflow": (
        {
            "steps": [
                {"id": "sign", "after": ["compare"]},
                {"id": "compare", "after": ["export"], "status": "failed"},
                {"id": "export", "status": "passed"},
            ]
        },
        {"order": ["export", "compare", "sign"], "stop_at": "compare"},
    ),
    "evaluate": (
        {
            "cases": [
                {"query": "Harbor palette", "expected": "wiki/Harbor.md"},
                {"query": "quasar", "expected": None},
            ]
        },
        {"top1": 1, "top3": 1, "correct_unknowns": 1},
    ),
}


def cli(skill, payload):
    return subprocess.run(
        [
            sys.executable,
            "-c",
            "from aura_mind.cli.main import main; raise SystemExit(main())",
            "analyze",
            skill,
        ],
        input=json.dumps(payload),
        text=True,
        capture_output=True,
    )


@pytest.mark.asyncio
async def test_cli_mcp_parity():
    params = StdioServerParameters(
        command=sys.executable,
        args=["-c", "from aura_mind.mcp.server import main;main()"],
    )
    async with stdio_client(params) as (r, w), ClientSession(r, w) as c:
        await c.initialize()
        for skill, (payload, expected) in CASES.items():
            proc = await asyncio.to_thread(cli, skill, payload)
            assert proc.returncode == 0, proc.stderr
            result = await c.call_tool(
                "aura_analyze", {"skill": skill, "payload": payload}
            )
            assert not result.isError, result
            assert result.structuredContent == json.loads(proc.stdout)
            assert all(result.structuredContent[k] == v for k, v in expected.items())
        bad = await c.call_tool(
            "aura_analyze", {"skill": "workflow", "payload": {"steps": []}}
        )
        assert bad.isError


def test_other_project(lab):
    header = "---\nprivate: false\nstatus: approved\n---\n"
    (lab / "wiki/Notes.md").write_text(header + "cobalt finish")
    (lab / "wiki/Answers.md").write_text(header + "cobalt finish\n" * 5)
    result = analyze(
        "evaluate",
        dict(
            exclude=["wiki/Answers.md"],
            cases=[
                dict(query="cobalt", expected="wiki/Notes.md", line=5),
                dict(query="cobalt", expected="wiki/Notes.md", line=6),
                dict(query="quasar", expected=None),
                dict(query="finish", expected=None),
            ],
        ),
    )
    assert [r["passed"] for r in result["results"]] == [True, False, True, False]
    assert result["top1"] == result["top3"] == result["correct_unknowns"] == 1
    assert result["unknown"] == result["answerable"] == 2


def test_failed_suite_exit():
    assert (
        cli(
            "evaluate", {"cases": [dict(query="Harbor palette", expected=None)]}
        ).returncode
        == 1
    )
    assert cli("evaluate", {"cases": []}).returncode == 2


@pytest.mark.parametrize(
    "skill,payload",
    [
        ("workflow", {"steps": [{"id": "A", "after": ["A"]}]}),
        ("workflow", {"steps": [{"id": "A", "after": ["B"]}]}),
        ("workflow", {"steps": [{"id": "A"}, {"id": "A"}]}),
        (
            "research",
            {"claims": [{"id": "A", "kind": "copy", "value": "1", "replaces": "A"}]},
        ),
        (
            "ingest",
            dict(
                source="A",
                version="v1",
                pages=2,
                read_pages=[1],
                items=[dict(id="B", page=2, kind="task")],
            ),
        ),
        (
            "learn",
            dict(days=1, observations=[dict(day=2, event="B", outcome="success")]),
        ),
        (
            "challenge",
            dict(arguments=[dict(id="a", side="against", strength=True, priority=1)]),
        ),
        ("evaluate", dict(cases=[dict(query="empty", expected=None, line=1)])),
        ("evaluate", dict(cases=[dict(query=" ", expected=None)])),
        ("evaluate", dict(cases=[dict(query="abc", expected="A")], exclude=["A"])),
    ],
)
def test_bad_input(skill, payload):
    with pytest.raises(ValueError):
        analyze(skill, payload)


def test_conflicting_data():
    totals = analyze(
        "compress",
        dict(
            entries=[
                dict(id="a", event="fee", amount=5),
                dict(id="b", event="fee", amount=6),
            ]
        ),
    )
    assert totals["known_total"] is None and totals["conflicts"] == ["fee"]
    lessons = analyze(
        "learn",
        dict(
            days=1,
            observations=[
                dict(event="a", day=1, outcome=s) for s in ("success", "failure")
            ],
        ),
    )
    assert (
        lessons["conflicts"] == ["a"]
        and not lessons["failures"]
        and not lessons["successes"]
    )
