"""Stage project instructions and skills in a new experimental client directory."""

import argparse
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOSTS = {
    "codex": ("AGENTS.md", ".agents"),
    "claude-code": ("CLAUDE.md", ".claude"),
    "antigravity": ("GEMINI.md", ".agents"),
}


def stage(host: str, destination: Path, source: Path = ROOT) -> None:
    instructions, directory = HOSTS[host]
    # Require a fresh project so no instructions or skills can be overwritten.
    destination.mkdir(exist_ok=False)
    shutil.copyfile(ROOT / "adapters/lab-instructions.md", destination / instructions)
    shutil.copytree(source / "skills", destination / directory / "skills")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("host", choices=HOSTS)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    try:
        stage(args.host, args.destination)
    except FileExistsError:
        parser.error(
            "Choose a new lab directory. Existing projects are left untouched."
        )
