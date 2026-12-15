import pytest

from aura_mind.engines.memory import compare


@pytest.mark.parametrize(
    "a,b",
    [
        ("Do use it", "Do not use it"),
        ("Use it", "Never use it"),
        ("Allow it", "Avoid it"),
        ("Use v1", "Use v2"),
        ("Wait 3 days", "Wait 5 days"),
        ("Use audio", "No audio"),
        ("Always wait", "Wait"),
    ],
)
def test_review_changes(a, b):
    assert compare(a, b) == "review meaning"
