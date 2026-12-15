import pytest

from aura_mind.core.permissions import require_write
from aura_mind.core.vault import notes, read
from aura_mind.engines.search import search


@pytest.mark.parametrize(
    "path",
    [
        "../README.md",
        "wiki/../README.md",
        "daily/Journal.md",
        "me/private/Secret.md",
        "wiki/Pending.md",
        "wiki/Private.md",
        "C:/other.md",
        "wiki\\Harbor.md",
        "wiki/Harbor.md:ads",
    ],
)
def test_hidden(path):
    assert read(path) is None


def test_no_leaks():
    assert len(dict(notes())) == 3
    assert not search("SECRET_CANARY PRIVATE_SENTINEL PENDING_CANARY DAILY_SENTINEL")
    with pytest.raises(PermissionError):
        require_write()
