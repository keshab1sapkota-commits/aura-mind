"""Explicit read-only profile for representative synthetic Obsidian workspaces."""

import os
import re
import stat
import unicodedata

from .privacy import FOLDERS, Skipped, _inspect, warn_scan
from .redact import redact

# Only these paths are traversed. Never inventory other top-level entries.
ROOTS = {
    "wiki": ("wiki", "Home.md", "studio/assets.md"),
    "projects": ("studio/projects",),
    "board": ("Agent Board.md",),
}
BLOCKED = {
    "me",
    "private",
    "daily",
    "archive",
    "raw",
    "pending",
    "things to approve",
    "credentials",
    "secrets",
    "rejected",
    "drafts",
    "trash",
    "templates",
}


def allowed(part):
    return bool(
        part
        and part.strip() == part
        and not part.startswith(".")
        and not part.endswith(".")
        and part.casefold() not in BLOCKED
        and not re.fullmatch(
            r"(?i)(?:CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|(?:COM|LPT)[0-9¹²³])",
            part.split(".")[0].rstrip(),
        )
        and all(
            c not in '\\/:*?"<>|~' and not unicodedata.category(c).startswith("C")
            for c in part
        )
        and redact(part) == part
    )


class Profile:
    def __init__(self, path):
        # No discovery, expansion or fallback to sample data on errors.
        if (
            not path.is_absolute()
            or ".." in path.parts
            or path.anchor.startswith("\\\\")
        ):
            raise ValueError("Choose an absolute local path to a synthetic vault")
        for parent in [*reversed(path.parents), path]:
            if not stat.S_ISDIR(_inspect(parent).st_mode):
                raise ValueError("Invalid vault directory")
        self.root = path
        self.index = None
        self.aliases = {}
        if not stat.S_ISDIR(_inspect(path / "wiki").st_mode):
            raise ValueError("Expected a wiki directory")

    def checked(self, name):
        if not name.endswith(".md") or not (
            name in {"Home.md", "Agent Board.md", "studio/assets.md"}
            or name.startswith(("wiki/", "studio/projects/"))
        ):
            raise Skipped("unsupported_name")
        parts = name.split("/")
        if len(parts) > 32 or not all(allowed(p) for p in parts):
            raise Skipped("unsupported_name")
        current = self.root
        for part in parts:
            if not stat.S_ISDIR(_inspect(current).st_mode):
                raise Skipped("unreadable")
            current = current / part
        return current

    def candidates(self, skipped=None, folders=FOLDERS):
        def issue(reason):
            warn_scan()
            if skipped is not None:
                skipped[reason] += 1

        def walk(path, depth=0):
            try:
                info = _inspect(path)
                if stat.S_ISDIR(info.st_mode):
                    if depth >= 31:
                        issue("depth_limit")
                        return
                    if path.suffix.casefold() == ".md":
                        issue("unsupported_name")
                        return
                    with os.scandir(path) as entries:
                        for entry in entries:
                            if not allowed(entry.name):
                                continue
                            try:
                                if entry.name.endswith(".md") and entry.is_file(
                                    follow_symlinks=False
                                ):
                                    name = (
                                        (path / entry.name)
                                        .relative_to(self.root)
                                        .as_posix()
                                    )
                                    yield name, entry.stat(follow_symlinks=False)
                                elif not entry.is_file(follow_symlinks=False):
                                    yield from walk(path / entry.name, depth + 1)
                            except OSError:
                                issue("unreadable")
                elif path.suffix == ".md" and stat.S_ISREG(info.st_mode):
                    name = path.relative_to(self.root).as_posix()
                    self.checked(name)
                    yield name, info
            except FileNotFoundError:
                if depth or path.name == "wiki":
                    issue("unreadable")
            except Skipped as exc:
                issue(str(exc))
            except OSError:
                issue("unreadable")

        try:
            if not stat.S_ISDIR(_inspect(self.root).st_mode):
                raise Skipped("unreadable")
        except (OSError, Skipped):
            issue("unreadable")
            return
        for folder in folders:
            for part in ROOTS[folder]:
                try:
                    if "/" in part:
                        _inspect(self.root / "studio")
                    yield from walk(self.root / part)
                except FileNotFoundError:
                    continue
                except (Skipped, OSError):
                    issue("unreadable")
