"""Bind a local Windows stdio session to the client that created both pipes."""

import ctypes
import hashlib
import json
import os
import sys
from ctypes import wintypes as w
from pathlib import Path


def _client_for_image(image: Path) -> str | None:
    home = Path.home()
    vendor = (
        home / "AppData/Roaming/npm/node_modules/@openai/codex/node_modules/@openai"
    )
    images = {
        home / ".local/bin/claude.exe": "claude-code",
        home / "AppData/Local/agy/bin/agy.exe": "antigravity",
        vendor / "codex-win32-x64/vendor/x86_64-pc-windows-msvc/bin/codex.exe": "codex",
        vendor
        / "codex-win32-arm64/vendor/aarch64-pc-windows-msvc/bin/codex.exe": "codex",
    }
    if image in images:
        return images[image]
    # Optional operator-provided pins. Never trust a basename or information
    # supplied in a tool request. A client upgrade requires a new digest.
    policy = os.environ.get("AURA_CLIENT_PINS")
    if not policy:
        return None
    path = Path(policy)
    if (
        not path.is_absolute()
        or path.stat().st_size > 16384
        or path.resolve(strict=True) != path
    ):
        return None
    rules = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(rules, dict):
        return None
    matches = []
    for name, pin in rules.items():
        if name not in ("codex", "antigravity", "claude-code") or not isinstance(
            pin, dict
        ):
            return None
        if not isinstance(pin.get("path"), str) or image != Path(pin["path"]):
            continue
        if not image.is_absolute() or image.resolve(strict=True) != image:
            return None
        with image.open("rb") as stream:
            if hashlib.file_digest(stream, "sha256").hexdigest() == pin.get("sha256"):
                matches.append(name)
    return matches[0] if len(matches) == 1 else None


def _pipe_image():
    import msvcrt

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.restype = w.HANDLE
    peers = set()
    for stream in (sys.stdin, sys.stdout):
        handle = w.HANDLE(msvcrt.get_osfhandle(stream.fileno()))
        for query in (
            kernel.GetNamedPipeServerProcessId,
            kernel.GetNamedPipeClientProcessId,
        ):
            pid = w.DWORD()
            if not query(handle, ctypes.byref(pid)):
                raise ctypes.WinError(ctypes.get_last_error())
            peers.add(pid.value)
    if len(peers) != 1:
        raise PermissionError("Mismatched client pipes")
    process = kernel.OpenProcess(
        0x1000, False, peers.pop()
    )  # QUERY_LIMITED_INFORMATION
    if not process:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        path = ctypes.create_unicode_buffer(32768)
        size = w.DWORD(len(path))
        if not kernel.QueryFullProcessImageNameW(
            w.HANDLE(process), 0, path, ctypes.byref(size)
        ):
            raise ctypes.WinError(ctypes.get_last_error())
        return Path(path.value)
    finally:
        kernel.CloseHandle(w.HANDLE(process))


def peer_identity():
    """Never infer identity from clientInfo, a tool argument or a name flag."""
    if sys.platform != "win32":
        return None
    try:
        return _client_for_image(_pipe_image())
    except (OSError, ValueError, AttributeError, RecursionError, RuntimeError):
        return None
