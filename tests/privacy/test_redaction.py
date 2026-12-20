import json
import sys

import pytest

from aura_mind.cli.main import main
from aura_mind.core.privacy import CHUNK_BYTES
from aura_mind.core.redact import redact
from aura_mind.core.vault import read, read_page
from aura_mind.engines.context import briefing
from aura_mind.mcp.server import aura_read, aura_search


@pytest.mark.parametrize(
    "line",
    [
        "FAKE_PASSWORD=Needle81 FAKE_API_KEY=Needle82",
        'Password: "Needle81 several words" and api-key: Needle82',
        '{"access_token":"Needle81", "refresh_token": "Needle82"}',
        "Authorization: Bearer Needle81",
        "client_secret = Needle81",
        "-----BEGIN PRIVATE KEY-----\nNeedle81\n-----END PRIVATE KEY-----",
    ],
)
def test_mask_before_all_views(lab, monkeypatch, capsys, line):
    name = "projects/Glass.md"
    (lab / name).write_text(
        "---\nstatus: approved\nprivate: false\n---\nGlass owner Tia. "
        + line
        + "\nPublic detail",
        encoding="utf8",
    )
    assert not aura_search("Needle81")
    for value in (
        read(name),
        aura_read(name),
        str(aura_search("Glass")),
        briefing("Glass")["text"],
    ):
        assert "Needle" not in value and "Tia" in value and "[REDACTED]" in value
    monkeypatch.setattr(sys, "argv", ["aura", "read", name])
    assert not main()
    assert "Needle" not in json.loads(capsys.readouterr().out)


def test_mask_before_stream_and_page_boundaries(lab):
    name = "wiki/Account.md"
    head = b"---\nstatus: approved\nprivate: false\n---\n"
    (lab / name).write_bytes(head.ljust(CHUNK_BYTES - 4) + b"API_KEY=Needle81\nKeep")
    assert "Needle" not in str(read_page(name, CHUNK_BYTES - 40, 50))
    assert "Needle" not in str(read_page(name, -18))
    assert read_page(name, -4)["text"] == "Keep"


def test_plain_discussion_keeps_words():
    text = "Discuss the password reset and API key policy."
    assert redact(text) == text
