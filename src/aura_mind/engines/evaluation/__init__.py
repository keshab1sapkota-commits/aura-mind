from ..search import search


def evaluate():
    cases = [
        ("Harbor palette", "wiki/Harbor.md"),
        ("proof owner", "projects/Proof.md"),
        ("review request", "board/Requests.md"),
        ("quasar", None),
    ]
    results = []
    for query, gold in cases:
        hits = [h["path"] for h in search(query, 3)]
        results.append(
            {
                "query": query,
                "expected": gold,
                "passed": gold in hits if gold else not hits,
            }
        )
    return results
