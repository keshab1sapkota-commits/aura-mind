import re
import stat
from collections import Counter
from datetime import date

import yaml

from . import privacy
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
    if privacy.active_profile():
        return _profile_header(meta)
    if meta.get("private") is not False or meta.get("status") != "approved":
        raise Skipped("restricted")
    if "superseded_by" in meta:
        raise Skipped("superseded")


def _profile_header(meta):
    if any(not isinstance(key, str) or key.strip() != key for key in meta):
        raise Skipped("invalid_metadata")
    meta = {k.casefold(): v for k, v in meta.items()}
    if "superseded_by" in meta:
        raise Skipped("superseded")
    if any(name in meta for name in ("confidential", "sensitive", "secret")):
        raise Skipped("restricted")
    if "type" in meta and (
        not isinstance(meta["type"], str)
        or meta["type"].strip().casefold()
        in {"personal", "private", "approval", "credential"}
    ):
        raise Skipped("restricted")
    if (
        meta.get("private", False) is not False
        or meta.get("draft", False) is not False
        or meta.get("restricted", False) is not False
        or meta.get("visibility", "public") != "public"
        or (
            meta.get("status", "active")
            not in (
                "active",
                "approved",
                "paused",
                "planned",
                "done",
                "published",
                "verified",
                "current",
            )
            and not (meta.get("type") == "question" and meta.get("status") == "open")
        )
    ):
        raise Skipped("restricted")
    return {
        k: redact(str(v))[:160]
        for k, v in meta.items()
        if k
        in {
            "type",
            "status",
            "updated",
            "created",
            "last_worked",
            "last_agent",
            "next_action",
            "evidence",
            "waiting_on",
            "confidence",
            "date",
        }
        and isinstance(v, (str, date))
    }


def _profile_note(path):
    text = "".join(note_chunks(path)).replace("\r\n", "\n")
    # Plain Markdown is allowed only in the explicitly selected profile.
    if not text.startswith("---"):
        if text.lstrip("\ufeff \n\t").startswith("---"):
            raise Skipped("invalid_metadata")
        return {}, text
    header, separator, body = text[4:].partition("\n---")
    if (
        not text.startswith("---\n")
        or not separator
        or (body and not body.startswith("\n"))
        or len(header.encode()) > 65536
    ):
        raise Skipped("invalid_metadata")
    info = _validate_header(header)
    # Index a small allowlist of public scalar fields at their original lines.
    rows = [""]
    for row in header.split("\n"):
        key = row.partition(":")[0].casefold()
        rows.append(
            f"{key.replace('_', ' ')}: {info[key]}"
            if key in info and "\n" not in info[key]
            else ""
        )
    return info, "\n".join([*rows, ""]) + body


def metadata(path):
    if not privacy.active_profile():
        return {}
    try:
        return _profile_note(path)[0]
    except (Skipped, OSError, UnicodeDecodeError):
        return {}


def _raw_parts(path):
    if privacy.active_profile():
        yield _profile_note(path)[1]
        return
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
    if not privacy.active_profile() and not offset and page["next_offset"] is None:
        return page["text"]
    return {"available": True, **page, "metadata": metadata(path)}


def read(path):
    try:
        return _body(path)
    except Skipped as exc:
        if not isinstance(exc.__cause__, FileNotFoundError) and str(exc) not in {
            "restricted",
            "superseded",
        }:
            privacy.warn_scan()
        return None


def candidates(skipped: Counter, folders=FOLDERS):
    """Scan only approved roots. Count a nested folder once without entering it."""
    profile = privacy.active_profile()
    if profile:
        for name, info in profile.candidates(skipped, folders):
            yield name, profile.root / name, info
        return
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
    if set(skipped) - {"restricted", "superseded"}:
        privacy.warn_scan()
