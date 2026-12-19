import re
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache

from ...core.vault import candidates, read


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


def _terms(text):
    text = re.sub(r"\bin charge of\b", "owner", text, flags=re.I)
    aliases = {"responsible": "owner", "owns": "owner", "ownership": "owner"}
    return {aliases.get(t, t) for t in tokens(text) if t not in {"s", "does", "are"}}


@lru_cache(maxsize=8192)
def _index(file, stamp, path):
    # Candidate terms only. Never return cached text or trust a cached permission.
    body = read(path)
    if body is None:
        return ()
    return tuple(
        (i, _terms(line), _terms(re.sub(r"\[\[.*?\]\]", "", line)))
        for i, line in enumerate(body.splitlines(), 1)
        if line.strip()
    )


def _entry(candidate):
    path, file, info = candidate
    stamp = (
        info.st_ino,
        info.st_size,
        info.st_mtime_ns,
        info.st_ctime_ns,
        info.st_nlink,
    )
    return path, _terms(file.stem), _index(file, stamp, path)


def _entries():
    files = list(candidates(Counter()))
    if len(files) < 256:
        yield from map(_entry, files)
        return
    # Overlap filesystem waits on first use while keeping tie order deterministic.
    with ThreadPoolExecutor(max_workers=8) as pool:
        yield from pool.map(_entry, files)


def search(query, limit=5, *, exclude=()):
    keys = _terms(query)
    limit = min(limit, 10)
    if not keys or limit <= 0:
        return []
    ranked = []
    for path, title, index in _entries():
        if path in exclude:
            continue
        for number, terms, plain in index:
            overlap = keys & terms
            # A project name alone is insufficient for a multi-term question.
            # A matching note title can break a near miss for a detailed
            # question. Require independent evidence in the passage itself.
            title_support = len(keys & plain) >= 3 and bool((keys - terms) & title)
            if not overlap or (len(overlap) + int(title_support)) * 2 < len(keys):
                continue
            if (
                len(keys) > 1
                and len(overlap) == 1
                and (overlap <= title or overlap == {"owner"})
            ):
                continue
            score = (len(overlap), len(keys & plain), len(keys & title))
            ranked.append((score, path, number, terms))
    hits = []
    checked = {}
    for score, path, number, terms in sorted(ranked, key=lambda r: r[0], reverse=True):
        if path not in checked:
            checked[path] = (read(path) or "").splitlines()
        lines = checked[path]
        if number > len(lines) or _terms(lines[number - 1]) != terms:
            continue
        hits.append(
            {
                "path": path,
                "line": number,
                "excerpt": lines[number - 1][:300],
                "matches": score[0],
            }
        )
        if len(hits) == limit:
            break
    return hits
