from aura_mind.core.vault import read
from aura_mind.engines.collaboration import requests
from aura_mind.engines.context import briefing
from aura_mind.engines.evaluation import evaluate
from aura_mind.engines.graph import graph
from aura_mind.engines.health import check
from aura_mind.engines.search import search


def test_lab():
    assert len(requests()) == 1
    assert "Mira" in briefing()["text"]
    assert check()["unresolved"] == []
    assert len(graph()) == 3
    assert all(r["passed"] for r in evaluate())
    for h in search("Harbor palette"):
        assert h["excerpt"] == read(h["path"]).splitlines()[h["line"] - 1]
