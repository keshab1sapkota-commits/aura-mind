from ..core.config import SKILLS


def catalog():
    return sorted(
        p.parent.name.removeprefix("aura-") for p in SKILLS.glob("aura-*/SKILL.md")
    )


def guide(name):
    if name not in catalog():
        raise ValueError("Unknown skill")
    return (SKILLS / f"aura-{name}" / "SKILL.md").read_text(encoding="utf-8")
