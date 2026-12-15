import re
import stat
from base64 import urlsafe_b64encode
from hashlib import sha256
from importlib.metadata import PackageNotFoundError, files

from .config import DATA, LAB

FOLDERS = ("wiki", "projects", "board")
MAX_BYTES = 65536


class Skipped(Exception):
    """Only a fixed reason code may reach the health report."""


def _inspect(path):
    info = path.lstat()
    attrs = getattr(info, "st_file_attributes", 0)
    if stat.S_ISLNK(info.st_mode) or attrs & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise Skipped("linked")
    return info


def checked_folder(folder):
    if folder not in FOLDERS:
        raise Skipped("unsupported_name")
    root = LAB / folder
    for part in (LAB, root):
        if not stat.S_ISDIR(_inspect(part).st_mode):
            raise Skipped("unreadable")
    return root


def _wheel_hash(path):
    # uv can hard-link installed resources to its package cache. Only trust
    # bytes listed for this exact bundled path in the installed wheel RECORD.
    if LAB == DATA / "lab":
        try:
            for entry in files("aura-mind") or ():
                if (
                    entry.locate() == path
                    and entry.hash
                    and entry.hash.mode == "sha256"
                ):
                    return entry.hash.value
        except PackageNotFoundError:
            pass
    raise Skipped("linked")


def note_bytes(name):
    folder, _, filename = name.partition("/")
    if not re.fullmatch(r"[A-Za-z0-9 _-]+\.md", filename):
        raise Skipped("unsupported_name")
    path = checked_folder(folder) / filename
    info = _inspect(path)
    if not stat.S_ISREG(info.st_mode) or not path.resolve().is_relative_to(
        LAB.resolve()
    ):
        raise Skipped("unsupported_file")
    if info.st_size > MAX_BYTES:
        raise Skipped("oversized")
    expected = _wheel_hash(path) if info.st_nlink != 1 else None
    with path.open("rb") as stream:
        raw = stream.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        raise Skipped("oversized")
    if expected is not None:
        digest = urlsafe_b64encode(sha256(raw).digest()).decode("ascii").rstrip("=")
        if digest != expected:
            raise Skipped("linked")
    return raw
