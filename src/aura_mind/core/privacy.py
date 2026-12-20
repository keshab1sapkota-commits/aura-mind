import codecs
import os
import stat
import unicodedata
from base64 import urlsafe_b64encode
from hashlib import sha256
from importlib.metadata import PackageNotFoundError, files
from pathlib import Path
from threading import Lock

from .config import DATA, LAB

FOLDERS = ("wiki", "projects", "board")
MAX_BYTES = 2 * 1024 * 1024
CHUNK_BYTES = 16384


_profile = None
_scan_generation = 0
_scan_lock = Lock()


def active_profile():
    return _profile


def warn_scan():
    # A worker may encounter an unreadable file while another worker is
    # searching. Overlapping scans conservatively report the same gap.
    global _scan_generation
    with _scan_lock:
        _scan_generation += 1


def coverage_start():
    return _scan_generation


def with_coverage(result, start):
    if start == _scan_generation:
        return result
    warning = {
        "incomplete": True,
        "warning": "Some content could not be checked. Run aura_health before drawing conclusions.",
    }
    if isinstance(result, list):
        return [{**row, **warning} for row in result] or [warning]
    return {**result, **warning}


def select_vault(path, index=None, aliases=None):
    """Select one explicit fictional workspace before starting any tools."""
    global LAB, _profile
    from .profile import Profile

    profile = Profile(Path(path))
    if index is not None:
        from .qmd import snapshot

        profile.index = snapshot(index)
    profile.aliases = aliases or {}
    LAB = profile.root
    _profile = profile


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


if os.name == "nt":
    import ctypes
    import msvcrt
    from ctypes import wintypes

    _final_path = ctypes.WinDLL(
        "kernel32", use_last_error=True
    ).GetFinalPathNameByHandleW
    _final_path.argtypes = [
        wintypes.HANDLE,
        wintypes.LPWSTR,
        wintypes.DWORD,
        wintypes.DWORD,
    ]
    _final_path.restype = wintypes.DWORD


def _verify_open_file(stream, path, info):
    """Check the file actually opened, before decoding any of its contents."""
    opened = os.fstat(stream.fileno())
    if not os.path.samestat(info, opened) or info.st_nlink != opened.st_nlink:
        raise Skipped("linked")
    if os.name == "nt":
        # With a validated single filename, folder and lab, a matching final
        # path proves containment without reopening the file and all parents.
        handle = msvcrt.get_osfhandle(stream.fileno())
        buf = ctypes.create_unicode_buffer(512)
        length = _final_path(handle, buf, len(buf), 0)
        if length >= len(buf):
            buf = ctypes.create_unicode_buffer(length + 1)
            length = _final_path(handle, buf, len(buf), 0)
        if not 0 < length < len(buf):
            raise Skipped("unreadable")
        final = buf.value.removeprefix("\\\\?\\")
        if final.startswith("UNC\\"):
            final = "\\\\" + final[4:]
        if os.path.normcase(final) == os.path.normcase(os.path.abspath(path)):
            return
        if _profile is not None or os.path.normcase(final) != os.path.normcase(
            path.resolve(strict=True)
        ):
            raise Skipped("linked")
    if not path.resolve().is_relative_to(LAB.resolve()):
        raise Skipped("unsupported_file")


def note_chunks(name):
    """Consume to EOF before exposing data. Wheel integrity is checked last."""
    if _profile is not None:
        path = _profile.checked(name)
    else:
        folder, _, filename = name.partition("/")
        if not _valid_filename(filename):
            raise Skipped("unsupported_name")
        path = checked_folder(folder) / filename
    info = _inspect(path)
    if not stat.S_ISREG(info.st_mode):
        raise Skipped("unsupported_file")
    if info.st_size > MAX_BYTES:
        raise Skipped("oversized")
    expected = _wheel_hash(path) if info.st_nlink != 1 else None
    decoder = codecs.getincrementaldecoder("utf-8-sig")()
    hasher = sha256() if expected is not None else None
    size = 0
    with path.open("rb") as stream:
        _verify_open_file(stream, path, info)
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
