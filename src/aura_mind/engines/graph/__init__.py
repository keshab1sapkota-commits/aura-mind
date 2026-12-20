import re
from itertools import islice

from ...core.privacy import FOLDERS
from ...core.vault import notes, read

_LINK = re.compile(r"\[\[([^#|\]]+)")


def _edges(items, resolve):
    for source, body in items:
        for line, value in enumerate(body.splitlines(), 1):
            for target in _LINK.findall(value):
                yield {"source": source, "line": line, "target": resolve(target)}


def graph(corpus=None, *, path=None, offset=0, limit=None):
    """Resolve visible outgoing links, leaving ambiguous names unresolved."""
    if offset < 0 or (limit is not None and limit < 1):
        raise ValueError("Use a nonnegative offset and a positive limit")
    if path is not None and corpus is None:
        body = read(path)
        if body is None:
            return []
        items = [(path, body)]
        lookup = {}

        def resolve(target):
            if target not in lookup:
                paths = (
                    [target + ".md"]
                    if "/" in target
                    else [f"{folder}/{target}.md" for folder in FOLDERS]
                )
                hits = [p for p in paths if read(p) is not None]
                lookup[target] = hits[0] if len(hits) == 1 else None
            return lookup[target]
    else:
        if corpus is None:
            corpus = dict(notes())
        lookup = {}
        for source in corpus:
            stem = source[:-3]
            for key in {stem, stem.rsplit("/", 1)[-1]}:
                lookup[key] = None if key in lookup else source
        resolve = lookup.get
        items = (
            corpus.items()
            if path is None
            else [(path, corpus[path])]
            if path in corpus
            else []
        )
    return list(
        islice(
            _edges(items, resolve), offset, None if limit is None else offset + limit
        )
    )
