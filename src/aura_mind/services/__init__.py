import re

from ..core.config import ROOT, SKILLS


def catalog():
    return sorted(
        p.parent.name.removeprefix("aura-") for p in SKILLS.glob("aura-*/SKILL.md")
    )


def guide(name):
    if name not in catalog():
        raise ValueError("Unknown skill")
    return (SKILLS / f"aura-{name}" / "SKILL.md").read_text(encoding="utf-8")


def example_resource(group, name):
    extension = {"templates": ".md", "schemas": ".schema.json"}[group]
    if not re.fullmatch(r"[a-z]+(?:-[a-z]+)*", name):
        raise ValueError("Invalid resource name")
    path = ROOT / group / (name + extension)
    if (
        not path.is_file()
        or path.is_symlink()
        or not path.resolve().is_relative_to(ROOT.resolve())
    ):
        raise ValueError("Resource unavailable")
    return path.read_text(encoding="utf-8")
