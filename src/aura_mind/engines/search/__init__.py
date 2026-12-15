import re

from ...core.vault import notes


def tokens(text):
    return set(re.findall(r"\w+", text.casefold())) - {
        "a",
        "an",
        "of",
        "who",
        "which",
        "the",
        "is",
        "was",
        "did",
        "where",
        "we",
        "for",
        "what",
        "in",
        "to",
    }


def search(query, limit=5):
    keys = tokens(query)
    matches = []
    for path, body in notes():
        for number, line in enumerate(body.splitlines(), 1):
            overlap = keys & tokens(line)
            if overlap:
                matches.append(
                    {
                        "path": path,
                        "line": number,
                        "excerpt": line[:300],
                        "matches": len(overlap),
                    }
                )
    return sorted(matches, key=lambda item: -item["matches"])[: max(0, min(limit, 10))]
