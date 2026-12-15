from pathlib import Path

import yaml

PACKAGE = Path(__file__).resolve().parents[1]
DATA = PACKAGE / "data"
ROOT = DATA if DATA.is_dir() else PACKAGE.parents[1]
LAB = DATA / "lab" if DATA.is_dir() else ROOT / "tests/fixtures/experimental-vault"
SKILLS = ROOT / "skills"


def settings():
    return yaml.safe_load((ROOT / "config/default.yaml").read_text(encoding="utf-8"))
