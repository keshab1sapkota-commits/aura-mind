import os
import re
import sys
import unicodedata
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from itertools import islice
from threading import RLock
from typing import NamedTuple

from ...core import privacy
from ...core.vault import read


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


# Keep a year inside a prefixed identifier distinct from a calendar year.
_CODE_YEAR = re.compile(r"\b[a-z]+[-/](?:19|20)\d{2}\b", re.I)
_LEAD = re.compile(r"^(?:#+\s*)?(?:\d{4}-\d\d-\d\d\s+)?([^\W\d_]+)\b")


def _singular(word):
    # Conservative English noun variants only. Preserve codes and short names.
    if not (word.isascii() and word.isalpha() and len(word) >= 5):
        return word
    if word.endswith("ies"):
        return word[:-3] + "y"
    if word.endswith(("ches", "shes", "xes", "sses")):
        return word[:-2]
    if word.endswith("s") and not word.endswith(("ss", "us", "is", "as", "ous")):
        return word[:-1]
    return word


def _terms(text):
    text = re.sub(r"\bin charge of\b", "owner", text, flags=re.I)
    aliases = {"responsible": "owner", "owns": "owner", "ownership": "owner"}
    words = tokens(_CODE_YEAR.sub(lambda m: m[0][:-4], text))
    result = {
        _singular(aliases.get(t, t)) for t in words if t not in {"s", "does", "are"}
    }
    # Keep the association between prefix and number even when the same
    # number appears next to another prefix elsewhere on this line.
    if "-" in text or "/" in text:
        result.update(re.findall(r"\b[a-z]+[-/][0-9]+\b", text.casefold()))
    return result


CACHE_BYTES = 96 * 1024 * 1024
CACHE_NOTE_BYTES = 16384


def _lines(path):
    body = read(path)
    if body is None:
        return
    first = path.startswith("projects/")
    for i, line in enumerate(body.splitlines(), 1):
        if line.strip():
            terms = _terms(line)
            plain = (
                _terms(re.sub(r"\[\[[^\[\]]*\]\]", "", line)) if "[[" in line else terms
            )
            # A dated project log may identify its project only in the opening line.
            lead = _LEAD.match(line.strip()) if first else None
            first = False
            name = lead[1] if lead and lead[1][0].isupper() else ""
            yield i, terms, plain, name.casefold()


def candidates():
    """Enumerate directory metadata only. Authorization remains in read()."""
    for folder in privacy.FOLDERS:
        try:
            with os.scandir(privacy.checked_folder(folder)) as entries:
                for file in entries:
                    if not file.name.endswith(".md"):
                        continue
                    try:
                        info = file.stat(follow_symlinks=False)
                    except OSError:
                        continue
                    yield f"{folder}/{file.name}", info
        except (privacy.Skipped, OSError):
            continue


class CacheInfo(NamedTuple):
    hits: int
    misses: int
    files: int
    bytes: int


def _compact(terms):
    return tuple(sys.intern(word) for word in terms)


def _build(path):
    # Store only terms and line locations. Share repeated words across files.
    rows = []
    cost = 512 + sys.getsizeof(path)
    for number, terms, plain, lead in _lines(path):
        words = _compact(terms)
        direct = words if plain is terms else _compact(plain)
        rows.append((number, words, direct, lead))
        cost += 160 + sum(8 + sys.getsizeof(w) for w in words)
        if direct is not words:
            cost += sys.getsizeof(direct)
    return tuple(rows), cost


def _build_group(batch):
    return [(path, stamp, _build(path)) for path, stamp in batch]


class _TermCache:
    def __init__(self):
        self.lock = RLock()
        self.cache_clear()

    def cache_clear(self):
        with self.lock:
            self.root = privacy.LAB
            self.files = {}
            self.hits = self.misses = self.size = 0

    def cache_info(self):
        with self.lock:
            return CacheInfo(self.hits, self.misses, len(self.files), self.size)

    def entries(self):
        with self.lock:
            if self.root != privacy.LAB:
                self.cache_clear()
            stale = set(self.files)
            with ThreadPoolExecutor(max_workers=4) as pool:
                changes = self._refresh(stale)
                while batch := list(islice(changes, 256)):
                    pending = []
                    for path, stamp, cached in batch:
                        if cached is not None:
                            yield path, cached
                        elif stamp is None:
                            yield path, _lines(path)
                        else:
                            pending.append((path, stamp))
                    groups = (pending[i : i + 16] for i in range(0, len(pending), 16))
                    for completed in pool.map(_build_group, groups):
                        for path, stamp, (rows, cost) in completed:
                            if rows and self.size + cost <= CACHE_BYTES:
                                self.files[path] = stamp, rows, cost
                                self.size += cost
                            yield path, rows
            for path in stale:
                self.size -= self.files.pop(path)[2]

    def _refresh(self, stale):
        for path, info in candidates():
            stale.discard(path)
            stamp = (
                info.st_size,
                info.st_mtime_ns,
                info.st_ctime_ns,
                info.st_ino,
                info.st_nlink,
            )
            entry = self.files.get(path)
            if entry is not None and entry[0] == stamp:
                self.hits += 1
                yield path, stamp, entry[1]
                continue
            if entry is not None:
                self.size -= self.files.pop(path)[2]
            self.misses += 1
            yield path, stamp if info.st_size <= CACHE_NOTE_BYTES else None, None


_index = _TermCache()


def _order(hit):
    score, path, number = hit[:3]
    folder, file = path.split("/", 1)
    return (
        *(-n for n in score),
        privacy.FOLDERS.index(folder),
        os.path.normcase(file),
        number,
    )


def _in_project(pattern, path, line):
    title = path.split("/", 1)[1][:-3]
    text = re.sub(r"\[\[[^\[\]]*\]\]", "", line)
    return pattern.search(title) or pattern.search(text)


def search(query, limit=5, *, exclude=(), project=None):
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
    scope = project.strip() if project else ""
    if project is not None and not scope:
        return []
    project_filter = (
        re.compile(r"(?<!\w)" + re.escape(scope) + r"(?!\w)", re.I) if scope else None
    )
    scope_terms = _terms(scope)
    named = set()
    ranked = []
    for path, index in _index.entries():
        if path in exclude:
            continue
        counts = None
        title = None
        scoped_lines = None
        for number, terms, plain, lead in index:
            if not scope and lead and lead in keys and len(lead) >= 3:
                named.add(lead)
            if keys.isdisjoint(terms) or not required.issubset(terms):
                continue
            if title is None:
                title = _terms(path.split("/", 1)[1][:-3])
                counts = Counter()
            overlap = keys.intersection(terms)
            # A project name alone is insufficient for a multi-term question.
            # A matching note title can break a near miss for a detailed
            # question. Require independent evidence in the passage itself.
            title_support = len(keys.intersection(plain)) >= 3 and bool(
                (keys - overlap) & title
            )
            if not overlap or (len(overlap) + int(title_support)) * 2 < len(keys):
                continue
            if (
                len(keys) > 1
                and len(overlap) == 1
                and (overlap <= title or overlap == {"owner"})
            ):
                continue
            if project_filter:
                # Reject unrelated passages before they consume this note's quota.
                if not (scope_terms.issubset(plain) or scope_terms <= title):
                    continue
                if scoped_lines is None:
                    scoped_lines = (read(path) or "").splitlines()
                if number > len(scoped_lines) or not _in_project(
                    project_filter, path, scoped_lines[number - 1]
                ):
                    continue
            score = (len(overlap), len(keys.intersection(plain)), len(keys & title))
            # A large repetitive note cannot contribute more than limit
            # results at any one rank. Keep ties in original line order.
            if counts[score] < limit:
                counts[score] += 1
                ranked.append((score, path, number, terms, plain, title))
    hits = []
    checked = {}
    for score, path, number, terms, plain, title in sorted(ranked, key=_order):
        # A link alone is not evidence that the passage is about the project.
        if named and named.isdisjoint(plain) and named.isdisjoint(title):
            continue
        if path not in checked:
            checked[path] = (read(path) or "").splitlines()
        lines = checked[path]
        if number > len(lines) or _terms(lines[number - 1]) != set(terms):
            continue
        if project_filter and not _in_project(project_filter, path, lines[number - 1]):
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
