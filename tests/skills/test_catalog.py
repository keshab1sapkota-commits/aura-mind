import json
from pathlib import Path

import yaml
from jsonschema import Draft202012Validator

from aura_mind.services import catalog, guide


def test_inventory():
    expected = {
        "memory": [
            "Remember",
            "Memory Scope",
            "Memory Promotion",
            "Forget",
            "Memory History",
        ],
        "ask": ["Ask", "Recall", "Prior Art"],
        "ingest": ["Ingest", "Brain Dump"],
        "connect": ["Connect", "Expand", "Knowledge Gap"],
        "correct": ["Correct", "Reconcile", "Deduplicate", "Corrections Log"],
        "crew": [
            "Crew",
            "Agent Board",
            "Handoff",
            "Activity Digest",
            "Claim",
            "Peer Review",
            "Shared Lessons",
        ],
        "context": [
            "Briefing",
            "Resume",
            "Context Loader",
            "Daily Briefing",
            "Wrap-up",
        ],
        "learn": [
            "Learn",
            "Pattern Detection",
            "Check-in",
            "Weekly Review",
            "Reflection",
        ],
        "challenge": ["Challenge", "Think"],
        "research": ["Research"],
        "workflow": ["Workflow"],
        "health": [
            "Health Check",
            "Vault Audit",
            "Tidy",
            "Index Management",
            "Privacy Audit",
        ],
        "compress": ["Summarize", "Fold"],
        "evaluate": ["Retrieval Evaluation"],
        "approval": ["Propose", "Inspect", "Apply"],
        "recovery": ["Checkpoint", "Recover", "Undo", "Change History"],
    }
    assert sorted(expected) == catalog()
    features = []
    for name in catalog():
        text = guide(name)
        assert yaml.safe_load(text.split("---")[1])["name"] == "aura-" + name
        actual = [s[2:] for s in text.splitlines() if s.startswith("- ")]
        assert actual == expected[name]
        features.extend(actual)
    assert len(set(features)) == len(features) == 53


def test_schemas():
    schemas = list(
        (Path(__file__).resolve().parents[2] / "schemas").glob("*.schema.json")
    )
    assert len(schemas) == 6
    for p in schemas:
        Draft202012Validator.check_schema(json.loads(p.read_text()))
