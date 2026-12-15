from collections import Counter

from ...core.vault import notes
from ..graph import graph


def check():
    skipped = Counter()
    corpus = dict(notes(skipped))
    return {
        "coverage": "Lab approved notes and simple wikilinks only",
        "ok": bool(corpus),
        "notes": len(corpus),
        "skipped": dict(skipped),
        "unresolved": [e for e in graph(corpus) if e["target"] is None],
    }
