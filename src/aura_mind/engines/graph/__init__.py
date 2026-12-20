import re
from itertools import islice

from ...core import privacy
from ...core.vault import notes, read

# Permit a bracketed phrase in a title, including at the end of the name.
_LINK = re.compile(r"(?<!\\)(!?)\[\[((?:[^\[\]]|\[[^\[\]]*\])+)\]\]")
_FENCE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
_INLINE = re.compile(r"(?<!`)(`+)(?!`).*?(?<!`)\1(?!`)")
_MEDIA = re.compile(
    r"\.(?:png|jpe?g|gif|bmp|webp|svg|avif|pdf|mp[34]|mov|webm|wav|m4a|ogg|flac)$",
    re.I,
)


def _links(body):
    fence = None
    for line, value in enumerate(body.splitlines(), 1):
        marker = _FENCE.match(value)
        if fence:
            if (
                marker
                and marker[1].startswith(fence)
                and not value[marker.end() :].strip()
            ):
                fence = None
            continue
        if marker:
            fence = marker[1]
            continue
        for match in _LINK.finditer(_INLINE.sub(" ", value)):
            target = match[2].split("|", 1)[0].removesuffix("\\").strip()
            name, anchor, _ = target.partition("#")
            name = name.strip()
            if match[1] and _MEDIA.search(name):
                continue
            if name or anchor:
                yield line, name.removesuffix(".md"), bool(match[1])


def _edges(items, resolve, target):
    for source, body in items:
        for line, name, embed in _links(body):
            dest = resolve(name) if name else source
            if target is not None and dest != target:
                continue
            edge = {"source": source, "line": line, "target": dest}
            # Don't echo paths to hidden folders or unbounded malformed links.
            if dest or ("/" not in name and "\\" not in name):
                edge["link"] = name[:256]
            if embed:
                edge["embed"] = True
            yield edge


def graph(corpus=None, *, path=None, target=None, offset=0, limit=None):
    """Resolve visible outgoing links or filter backlinks by destination path."""
    if offset < 0 or (limit is not None and limit < 1):
        raise ValueError("Use a nonnegative offset and a positive limit")
    if path is not None and corpus is None and privacy.active_profile() is None:
        body = read(path)
        if body is None:
            return []
        items = [(path, body)]
        lookup = {}

        def resolve(name):
            if name not in lookup:
                paths = (
                    [name + ".md"]
                    if "/" in name
                    else [f"{folder}/{name}.md" for folder in privacy.FOLDERS]
                )
                hits = [p for p in paths if read(p) is not None]
                lookup[name] = hits[0] if len(hits) == 1 else None
            return lookup[name]
    else:
        if corpus is None:
            corpus = dict(notes())
        lookup = {}
        exact = {}
        for source in corpus:
            stem = source[:-3]
            exact[stem] = source
            parts = stem.split("/")
            for start in range(len(parts)):
                key = "/".join(parts[start:])
                lookup[key] = None if key in lookup else source

        def resolve(name):
            if "/" in name and name in exact:
                return exact[name]
            return lookup.get(name)

        items = (
            corpus.items()
            if path is None
            else [(path, corpus[path])]
            if path in corpus
            else []
        )
    return list(
        islice(
            _edges(items, resolve, target),
            offset,
            None if limit is None else offset + limit,
        )
    )
