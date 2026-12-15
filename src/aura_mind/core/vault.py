import re

import yaml

from .config import LAB
from .privacy import allowed


class _NoteLoader(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        mapping = super().construct_mapping(node, deep=deep)
        # SafeLoader flattens merges, then collapses repeated keys in the dict.
        if len(mapping) != len(node.value):
            raise yaml.YAMLError("Repeated note property")
        return mapping


def read(path):
    if not allowed(path):
        return None
    try:
        text = (LAB / path).read_text(encoding="utf-8-sig")
        match = re.match(r"\A---\n(.*?)\n---\n", text, re.DOTALL)
        if not match:
            return None
        meta = yaml.load(match[1], Loader=_NoteLoader)
    except (OSError, yaml.YAMLError, ValueError, OverflowError, RecursionError):
        return None
    if (
        not isinstance(meta, dict)
        or meta.get("private") is not False
        or meta.get("status") != "approved"
    ):
        return None
    return "\n" * match[0].count("\n") + text[match.end() :]


def notes():
    for folder in ("wiki", "projects", "board"):
        root = LAB / folder
        if (
            not root.is_dir()
            or root.is_symlink()
            or getattr(root.lstat(), "st_file_attributes", 0) & 1024
        ):
            continue
        for file in sorted(root.glob("*.md")):
            name = file.relative_to(LAB).as_posix()
            body = read(name)
            if body is not None:
                yield name, body
