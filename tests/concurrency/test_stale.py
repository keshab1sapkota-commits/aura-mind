from aura_mind.safety.approvals import inspect


def test_stale():
    old = {"source": "1", "target": "2"}
    for key in old:
        assert inspect(old, {**old, key: "3"}, True, True).startswith("stale")
    assert inspect(old, old, True, False) == "awaiting authorization"
    assert inspect(old, old, True, True) == "preview only"
