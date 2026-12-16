import re
import stat
from collections import Counter

import yaml

from .privacy import FOLDERS, Skipped, checked_folder, note_bytes


class _NoteLoader(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        mapping = super().construct_mapping(node, deep=deep)
        # SafeLoader flattens merges, then collapses repeated keys in the dict.
        # Compare names without changing the exact keys required for access.
        names = {key.casefold() if isinstance(key, str) else key for key in mapping}
        if len(names) != len(node.value):
            raise yaml.YAMLError("Repeated note property")
        return mapping


def _body(path):
    try:
        text = note_bytes(path).decode("utf-8-sig").replace("\r\n", "\n")
    except UnicodeDecodeError as exc:
        raise Skipped("invalid_encoding") from exc
    except OSError as exc:
        raise Skipped("unreadable") from exc

    match = re.match(r"\A---\n(.*?)\n---\n", text, re.DOTALL)
    if not match:
        raise Skipped("invalid_metadata")
    try:
        meta = yaml.load(match[1], Loader=_NoteLoader)
    except Exception as exc:
        # Explicit YAML tags can raise arbitrary constructor errors outside YAMLError.
        raise Skipped("invalid_metadata") from exc
    if not isinstance(meta, dict):
        raise Skipped("invalid_metadata")
    if meta.get("private") is not False or meta.get("status") != "approved":
        raise Skipped("restricted")
    if "superseded_by" in meta:
        raise Skipped("superseded")
    return "\n" * match[0].count("\n") + text[match.end() :]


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
