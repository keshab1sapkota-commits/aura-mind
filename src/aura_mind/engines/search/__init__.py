import re
import unicodedata
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache

from ...core.vault import candidates, read


def _words(text):
    text = unicodedata.normalize("NFC", text.casefold())
    if text.isascii():
        return set(re.findall(r"\w+", text))
    words = set()
    word = []
    for ch in text + " ":
        if ch in "\ufe0e\ufe0f":
            continue
        category = unicodedata.category(ch)
        if ch == "_" or category[0] in "LN" or (word and category[0] == "M"):
            word.append(ch)
            continue
        if word:
            words.add("".join(word))
            word = []
        if category in {"So", "Sk"}:
            words.add(ch)
    return words


def tokens(text):
    return _words(text) - {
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
    result = {aliases.get(t, t) for t in tokens(text) if t not in {"s", "does", "are"}}
    # Keep the association between prefix and number even when the same
    # number appears next to another prefix elsewhere on this line.
    if "-" in text or "/" in text:
        result.update(re.findall(r"\b[a-z]+[-/][0-9]+\b", text.casefold()))
    return result


CACHE_FILES = 16384
CACHE_NOTE_BYTES = 16384


def _lines(path):
    body = read(path)
    if body is None:
        return
    for i, line in enumerate(body.splitlines(), 1):
        if line.strip():
            terms = _terms(line)
            plain = (
                _terms(re.sub(r"\[\[[^\[\]]*\]\]", "", line)) if "[[" in line else terms
            )
            yield i, terms, plain


@lru_cache(maxsize=CACHE_FILES)
def _index(file, stamp, path):
    # Candidate terms only. Never return cached text or trust cached permission.
    return tuple(_lines(path))


def _entry(item):
    position, candidate = item
    path, file, info = candidate
    # Keep a stable admission window: scanning overflow must not evict the
    # beginning of the next scan. Stream larger notes without retaining them.
    if position >= CACHE_FILES or info.st_size > CACHE_NOTE_BYTES:
        return path, _terms(file.stem), _lines(path)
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
        yield from map(_entry, enumerate(files))
        return
    # Overlap filesystem waits on first use while keeping tie order deterministic.
    with ThreadPoolExecutor(max_workers=8) as pool:
        yield from pool.map(_entry, enumerate(files))


def search(query, limit=5, *, exclude=()):
    keys = _terms(query)
    limit = min(limit, 10)
    if not keys or limit <= 0:
        return []
    # Partial term matches cannot substitute another lot, ticket or symbol.
    required = {
        key
        for key in keys
        if any(ch.isdigit() for ch in key)
        or unicodedata.category(key[0]) in {"So", "Sk"}
    }
    ranked = []
    for path, title, index in _entries():
        if path in exclude:
            continue
        counts = Counter()
        for number, terms, plain in index:
            if not required.issubset(terms):
                continue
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
            # A large repetitive note cannot contribute more than limit
            # results at any one rank. Keep ties in original line order.
            if counts[score] < limit:
                counts[score] += 1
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
