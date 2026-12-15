import json
import os
import subprocess
import sys


def test_captured_briefing_is_utf8_even_with_legacy_pipe_encoding(lab):
    text = "नेपाल → café ✓ 🌊"
    (lab / "projects/Example.md").write_text(
        f"---\nstatus: approved\nprivate: false\n---\n{text}", encoding="utf-8"
    )
    child = """
import sys
from pathlib import Path
from aura_mind.core import privacy
from aura_mind.cli.main import main
privacy.LAB = Path(sys.argv.pop(1))
sys.exit(main())
"""
    result = subprocess.run(
        [sys.executable, "-c", child, str(lab), "briefing"],
        env={**os.environ, "PYTHONIOENCODING": "cp1252"},
        capture_output=True,
    )
    assert result.returncode == 0, result.stderr
    assert text in json.loads(result.stdout.decode("utf-8"))["text"]
