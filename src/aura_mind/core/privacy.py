import codecs
import stat
import unicodedata
from base64 import urlsafe_b64encode
from hashlib import sha256
from importlib.metadata import PackageNotFoundError, files

from .config import DATA, LAB

FOLDERS = ("wiki", "projects", "board")
MAX_BYTES = 2 * 1024 * 1024
CHUNK_BYTES = 16384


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


def _valid_filename(filename):
    stem = filename.removesuffix(".md")
    if not stem or stem == filename or stem.strip() != stem:
        return False
    # Letters, combining marks, numbers and pictographs. No path syntax,
    # hidden control characters, alternate streams or Windows device names.
    if stem.upper() in {
        "CON",
        "PRN",
        "AUX",
        "NUL",
        *(prefix + digit for prefix in ("COM", "LPT") for digit in "0123456789¹²³"),
    }:
        return False
    return all(
        ch in " _-"
        or unicodedata.category(ch)[0] in "LMN"
        or unicodedata.category(ch) in {"So", "Sk"}
        for ch in stem
    )


def note_chunks(name):
    """Consume to EOF before exposing data. Wheel integrity is checked last."""
    folder, _, filename = name.partition("/")
    if not _valid_filename(filename):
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
    decoder = codecs.getincrementaldecoder("utf-8-sig")()
    hasher = sha256() if expected is not None else None
    size = 0
    with path.open("rb") as stream:
        while raw := stream.read(CHUNK_BYTES):
            size += len(raw)
            if size > MAX_BYTES:
                raise Skipped("oversized")
            if hasher is not None:
                hasher.update(raw)
            yield decoder.decode(raw)
    yield decoder.decode(b"", final=True)
    if hasher is not None:
        digest = urlsafe_b64encode(hasher.digest()).decode("ascii").rstrip("=")
        if digest != expected:
            raise Skipped("linked")
