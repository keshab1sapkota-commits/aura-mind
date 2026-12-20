import re
import subprocess
import sys
from pathlib import Path

import pytest

from aura_mind.services import catalog, guide

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.parametrize(
    "host,project_file,folder",
    [
        ("codex", "AGENTS.md", ".agents"),
        ("claude-code", "CLAUDE.md", ".claude"),
        (
            "antigravity",
            ".agents/plugins/aura-mind/rules/AGENTS.md",
            ".agents/plugins/aura-mind",
        ),
    ],
)
def test_stage_fresh_client(tmp_path, host, project_file, folder):
    project = tmp_path / "Lab é"
    cmd = [sys.executable, str(ROOT / "installer/stage_lab.py"), host, str(project)]
    subprocess.run(cmd, check=True, cwd=tmp_path)
    instructions = project / project_file
    assert (
        instructions.read_bytes()
        == (ROOT / "adapters/lab-instructions.md").read_bytes()
    )
    routes = set(
        re.findall(r"\baura-([a-z]+)", instructions.read_text(encoding="utf-8"))
    )
    assert {"correct", "connect", "health", "ask"} <= routes <= set(catalog())
    for name in catalog():
        path = project / folder / "skills" / f"aura-{name}"
        assert (path / "SKILL.md").read_text(encoding="utf-8") == guide(name)
        assert (path / "references/limits.md").is_file()
    instructions.write_text("custom instructions")
    result = subprocess.run(cmd, cwd=tmp_path, capture_output=True)
    assert result.returncode == 2
    assert instructions.read_text() == "custom instructions"
    assert set(p.name for p in project.iterdir()) == {
        Path(folder).parts[0],
        Path(project_file).parts[0],
    }
