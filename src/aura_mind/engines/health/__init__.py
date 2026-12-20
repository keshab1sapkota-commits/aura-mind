from collections import Counter

from ...core.privacy import active_profile
from ...core.vault import notes
from ..graph import graph


def check():
    skipped = Counter()
    corpus = dict(notes(skipped))
    unresolved = [e for e in graph(corpus) if e["target"] is None]
    incomplete = bool(set(skipped) - {"restricted", "superseded"})
    return {
        "coverage": "Read-only synthetic vault, permitted roots only"
        if active_profile()
        else "Lab approved notes and simple wikilinks only",
        "incomplete": incomplete,
        "ok": bool(corpus) and not incomplete and not unresolved,
        "notes": len(corpus),
        "skipped": dict(skipped),
        "unresolved": unresolved[:100],
        "unresolved_count": len(unresolved),
    }
