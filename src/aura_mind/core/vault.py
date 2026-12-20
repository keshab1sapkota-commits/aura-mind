import re
import stat
from collections import Counter

import yaml

from .privacy import FOLDERS, Skipped, checked_folder, note_chunks
from .redact import redact


class _NoteLoader(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        mapping = super().construct_mapping(node, deep=deep)
        # SafeLoader flattens merges, then collapses repeated keys in the dict.
        # Compare names without changing the exact keys required for access.
        names = {key.casefold() if isinstance(key, str) else key for key in mapping}
        if len(names) != len(node.value):
            raise yaml.YAMLError("Repeated note property")
        return mapping


def _validate_header(header):
    try:
        meta = yaml.load(header, Loader=_NoteLoader)
    except Exception as exc:
        # Explicit YAML tags may raise exceptions outside the YAML hierarchy.
        raise Skipped("invalid_metadata") from exc
    if not isinstance(meta, dict):
        raise Skipped("invalid_metadata")
    if meta.get("private") is not False or meta.get("status") != "approved":
        raise Skipped("restricted")
    if "superseded_by" in meta:
        raise Skipped("superseded")


def _raw_parts(path):
    chunks = iter(note_chunks(path))
    text = ""
    for piece in chunks:
        text += piece
        if len(text) >= 4 and not text.startswith(("---\n", "---\r")):
            raise Skipped("invalid_metadata")
        match = re.match(r"\A---\r?\n(.*?)\r?\n---\r?\n", text, re.DOTALL)
        if match:
            break
        if len(text) > 65536:
            raise Skipped("invalid_metadata")
    else:
        raise Skipped("invalid_metadata")
    if len(match[0].encode("utf-8")) > 65536:
        raise Skipped("invalid_metadata")
    header = match[1].replace("\r\n", "\n")
    # These two exact, complete headers have no optional or repeated fields.
    if header not in {
        "private: false\nstatus: approved",
        "status: approved\nprivate: false",
    }:
        _validate_header(header)
    yield "\n" * match[0].count("\n")
    carry = text[match.end() :]
    for piece in chunks:
        part = carry + piece
        carry = "\r" if part.endswith("\r") else ""
        if carry:
            part = part[:-1]
        yield part.replace("\r\n", "\n")
    yield carry


def _approved_parts(path):
    # Notes are capped at 2 MiB. Mask before choosing a page or excerpt.
    yield redact("".join(_raw_parts(path)))


def _body(path):
    try:
        return "".join(_approved_parts(path))
    except UnicodeDecodeError as exc:
        raise Skipped("invalid_encoding") from exc
    except OSError as exc:
        raise Skipped("unreadable") from exc


PAGE_CHARS = 4096


def read_page(path, offset=0, limit=PAGE_CHARS):
    """Bounded character window. A negative offset selects a window from the end."""
    if (
        type(offset) is not int
        or type(limit) is not int
        or not 1 <= limit <= PAGE_CHARS
        or offset < -PAGE_CHARS
    ):
        raise ValueError(
            "Use a nonnegative offset or a tail offset down to -4096, and a limit of 1–4096"
        )
    page = ""
    size = 0
    try:
        # Validate even bytes beyond the requested page before returning a result.
        for piece in _approved_parts(path):
            if offset < 0:
                page = (page + piece)[offset:]
            else:
                start = max(0, offset - size)
                page += piece[start : start + limit - len(page)]
            size += len(piece)
    except (Skipped, UnicodeDecodeError, OSError):
        return None
    if offset < 0:
        offset = max(0, size + offset)
        page = page[:limit]
    end = offset + len(page)
    return {
        "text": page,
        "offset": offset,
        "total": size,
        "next_offset": end if end < size else None,
    }


def read_window(path, offset=0, limit=PAGE_CHARS):
    page = read_page(path, offset, limit)
    if page is None:
        return None
    if not offset and page["next_offset"] is None:
        return page["text"]
    return page


def read(path):
    try:
        return _body(path)
    except Skipped:
        return None


def candidates(skipped: Counter, folders=FOLDERS):
    """Scan only approved roots. Count a nested folder once without entering it."""
    for folder in folders:
        try:
            entries = sorted(checked_folder(folder).iterdir())
        except Skipped as exc:
            skipped[str(exc)] += 1
            continue
        except OSError:
            skipped["unreadable"] += 1
            continue
        for file in entries:
            name = f"{folder}/{file.name}"
            try:
                info = file.lstat()
                if stat.S_ISDIR(info.st_mode):
                    skipped["nested_folder"] += 1
                elif file.suffix.lower() == ".md":
                    yield name, file, info
            except Skipped as exc:
                skipped[str(exc)] += 1
            except OSError:
                skipped["unreadable"] += 1


def notes(skipped: Counter | None = None, *, folders=FOLDERS):
    if skipped is None:
        skipped = Counter()
    for name, _, _ in candidates(skipped, folders):
        try:
            yield name, _body(name)
        except Skipped as exc:
            skipped[str(exc)] += 1
