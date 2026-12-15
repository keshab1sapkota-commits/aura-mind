from aura_mind.safety.recovery import preview


def test_intervening_edit():
    assert preview("a", "b", "c") == "conflict"
    assert preview("a", None, "b") == "manual review"
    assert preview("a", "b", "b") == "restore candidate"
