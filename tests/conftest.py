import pytest

from aura_mind.core import privacy, vault


@pytest.fixture
def lab(tmp_path, monkeypatch):
    for folder in ("wiki", "projects", "board"):
        (tmp_path / folder).mkdir()
    monkeypatch.setattr(privacy, "LAB", tmp_path)
    monkeypatch.setattr(vault, "LAB", tmp_path)
    return tmp_path
