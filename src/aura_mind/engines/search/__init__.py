import os
import re
import sys
import unicodedata
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from itertools import islice
from threading import RLock
from typing import NamedTuple

from ...core import privacy, qmd, vault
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
_LEAD = re.compile(r"^\d{4}-\d\d-\d\d\s+([^\W\d_]+)\b")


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


_HEADING = re.compile(r"^ {0,3}(#{1,6})\s+(.+)")
_UNSPACED = re.compile(
    r"[\u0e00-\u0e7f\u3040-\u30ff\u3400-\u9fff\U00020000-\U0002fa1f]"
)
_REPLACEMENT = re.compile(r"\b(?:replaces|supersedes|instead of|changed from)\b", re.I)
_STATUS_WORDS = frozenset(
    "replace supersede instead changed replaced superseded obsolete deprecated".split()
)
_OLD = re.compile(r"\b(?:replaced by|superseded|obsolete|deprecated)\b", re.I)


def _question(text):
    # Only list counts can be discarded. Keep years, measurements and IDs.
    text = re.sub(
        r"\b(?:top\s+\d{1,2}|\d{1,2}\s+(?=best\b|rules\b|tips\b|steps\b|ways\b))\b",
        "",
        text,
        flags=re.I,
    )
    keys = _terms(text)
    filler = {
        "how",
        "why",
        "when",
        "should",
        "would",
        "could",
        "please",
        "tell",
        "me",
        "choose",
        "chosen",
        "our",
        "best",
        "about",
        "can",
        "you",
        "find",
        "give",
        "use",
        "do",
        "and",
        "on",
        "from",
        "i",
        "be",
    }
    if {"last", "worked"} <= keys and "who" in _words(text):
        keys = (keys - {"worked"}) | {"agent"}
    if "loud" in keys and "how" in keys:
        keys.remove("loud")
        keys.add("loudness")
    return keys - filler or keys


def _overlap(keys, terms, unspaced):
    result = keys.intersection(terms)
    # Match the entire query word, never a partial code or isolated bigram.
    for key in unspaced - result:
        if any(key in term for term in terms):
            result.add(key)
    return result


def _lines(path):
    body = read(path)
    if body is None:
        return
    first = path.startswith("projects/")
    stack = {}
    headings = ()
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
            heading = _HEADING.match(line) if "#" in line else None
            if heading:
                level = len(heading[1])
                stack = {k: v for k, v in stack.items() if k < level}
                stack[level] = (i, _compact(plain))
                headings = tuple(stack.values())
            priority = 0
            if not terms.isdisjoint(_STATUS_WORDS):
                priority = (
                    1 if _REPLACEMENT.search(line) else -1 if _OLD.search(line) else 0
                )
            yield i, terms, plain, name.casefold(), headings, priority


def candidates():
    """Enumerate directory metadata only. Authorization remains in read()."""
    profile = privacy.active_profile()
    if profile is not None:
        yield from profile.candidates()
        return
    for folder in privacy.FOLDERS:
        try:
            with os.scandir(privacy.checked_folder(folder)) as entries:
                for file in entries:
                    if not file.name.endswith(".md"):
                        continue
                    try:
                        info = file.stat(follow_symlinks=False)
                    except OSError:
                        privacy.warn_scan()
                        continue
                    yield f"{folder}/{file.name}", info
        except (privacy.Skipped, OSError):
            privacy.warn_scan()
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
    for number, terms, plain, lead, headings, priority in _lines(path):
        words = _compact(terms)
        direct = words if plain is terms else _compact(plain)
        rows.append((number, words, direct, lead, headings, priority))
        if headings and number == headings[-1][0]:
            cost += 160 + sys.getsizeof(headings[-1][1])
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
            with ExitStack() as stack:
                pool = None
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
                    if not pending:
                        continue
                    if pool is None:
                        pool = stack.enter_context(ThreadPoolExecutor(max_workers=4))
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
    folder, _, file = path.partition("/")
    return (
        *(-n for n in score),
        privacy.FOLDERS.index(folder)
        if folder in privacy.FOLDERS
        else len(privacy.FOLDERS),
        os.path.normcase(path),
        number,
    )


def _in_project(pattern, path, line):
    title = path.split("/", 1)[-1][:-3]
    text = re.sub(r"\[\[[^\[\]]*\]\]", "", line)
    return pattern.search(title) or pattern.search(text)


def search(query, limit=5, *, exclude=(), project=None):
    keys = _question(query)
    if (profile := privacy.active_profile()) and profile.aliases:
        keys = {profile.aliases.get(k, k) for k in keys}
    unspaced = {
        k for k in keys if _UNSPACED.search(k) and not any(c.isdigit() for c in k)
    }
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
    hints = qmd.hints(privacy.active_profile(), query)
    named = set()
    ranked = []
    for path, index in _index.entries():
        if path in exclude:
            continue
        counts = None
        title = None
        scoped_lines = None
        previous = None
        for number, terms, plain, lead, headings, priority in index:
            if (
                not scope
                and lead
                and lead in keys
                and query.casefold().strip().startswith(lead + " ")
            ):
                named.add(lead)
            if not headings and not unspaced and keys.isdisjoint(terms):
                continue
            if headings is not previous:
                previous = headings
                context = set()
                for _, words in headings:
                    context.update(_overlap(keys, words, unspaced))
            is_heading = bool(headings and headings[-1][0] == number)
            if headings and not context and not unspaced and keys.isdisjoint(terms):
                continue
            direct = _overlap(keys, terms, unspaced)
            overlap = direct | context
            if (
                not overlap
                or not required <= overlap
                or (is_heading and len(keys) > 1 and not direct)
            ):
                continue
            if title is None:
                title = _terms(path.split("/", 1)[-1][:-3])
                counts = Counter()
            independent = _overlap(keys, plain, unspaced) | context
            title_support = len(independent) >= 3 and bool((keys - overlap) & title)
            if (len(overlap) + int(title_support)) * 2 < len(keys):
                continue
            if (
                len(keys) > 1
                and len(overlap) == 1
                and (overlap <= title or overlap == {"owner"} or not direct)
            ):
                continue
            if project_filter:
                if scoped_lines is None:
                    scoped_lines = (read(path) or "").splitlines()
                if number > len(scoped_lines) or not any(
                    _in_project(project_filter, path, scoped_lines[n - 1])
                    for n in (number, *(n for n, _ in headings))
                ):
                    continue
            score = (
                len(overlap),
                len(independent),
                priority,
                int(not is_heading),
                len(direct),
                len(keys & title),
                hints.get(path, 0),
            )
            # A large repetitive note cannot contribute more than limit
            # results at any one rank. Keep ties in original line order.
            if counts[score] < limit:
                counts[score] += 1
                ranked.append(
                    (score, path, number, terms, independent, title, headings)
                )
    hits = []
    checked = {}
    for score, path, number, terms, plain, title, headings in sorted(
        ranked, key=_order
    ):
        # A link alone is not evidence that the passage is about the project.
        if named and named.isdisjoint(plain) and named.isdisjoint(title):
            continue
        if path not in checked:
            checked[path] = (read(path) or "").splitlines()
        lines = checked[path]
        if (
            number > len(lines)
            or _terms(lines[number - 1]) != set(terms)
            or any(
                _terms(re.sub(r"\[\[[^\[\]]*\]\]", "", lines[n - 1])) != set(words)
                for n, words in headings
            )
        ):
            continue
        section = [lines[n - 1] for n, _ in headings if n != number]
        line = lines[number - 1]
        if project_filter and not any(
            _in_project(project_filter, path, value) for value in [line, *section]
        ):
            continue
        hit = {
            "path": path,
            "line": number,
            "excerpt": line if len(line) <= 300 else line[:299] + "…",
            "matches": score[0],
        }
        if len(line) > 300:
            hit["truncated"] = True
        if section:
            hit["section"] = " > ".join(value.lstrip("# ") for value in section)[:300]
        if score[2] == -1:
            hit["superseded"] = True
        if privacy.active_profile() is not None:
            hit["metadata"] = vault.metadata(path)
        hits.append(hit)
        if len(hits) == limit:
            break
    return hits
