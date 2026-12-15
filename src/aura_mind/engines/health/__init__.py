from ...core.vault import notes
from ..graph import graph


def check():
    return {
        "coverage": "Lab approved notes and simple wikilinks only",
        "notes": len(dict(notes())),
        "unresolved": [e for e in graph() if e["target"] is None],
    }
