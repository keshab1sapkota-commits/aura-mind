import re

from ...core.config import settings
from ...core.privacy import active_profile
from ...core.vault import metadata, notes
from ..collaboration import requests


def _priority(item):
    path = item[0].casefold()
    return 0 if "handoff" in path else 1 if "decision" in path else 2


def _project_text(path, body):
    if not active_profile():
        return body.strip()
    info = metadata(path)
    summary = [
        f"{k}: {info[k]}"
        for k in ("status", "last_worked", "next_action", "waiting_on")
        if k in info
    ]
    sections = re.split(r"(?m)(?=^## )", body)
    sections.sort(
        key=lambda s: (
            0
            if s.startswith("## Handoff")
            else 1
            if s.startswith("## Decisions")
            else 2
        )
    )
    return "\n".join(summary + [s.strip() for s in sections if s.strip()])


def briefing(project: str | None = None) -> dict:
    cap = settings()["context_bytes"]
    scope = project.strip() if project else ""
    pattern = (
        re.compile(r"(?<!\w)" + re.escape(scope) + r"(?!\w)", re.I) if scope else None
    )
    board = []
    for item in requests():
        if pattern and not (
            pattern.search(item["request"]) or pattern.search(item["path"][6:-3])
        ):
            continue
        address = f"For {item['receiver'] or 'unassigned'}"
        if item["sender"]:
            address += f" from {item['sender']}"
        board.append(f"{item['path']}:{item['line']} {address} {item['request']}")
    projects = [
        (p, _project_text(p, v))
        for p, v in notes(folders=("projects",))
        if not pattern
        or pattern.search(p.rsplit("/", 1)[-1][:-3])
        or not active_profile()
        and pattern.search(re.sub(r"\[\[[^\[\]]*\]\]", "", v))
    ]
    projects.sort(key=_priority)
    # Reserve room for each source before spending spare bytes on detail.
    chunks = [line.encode() for line in board]
    remaining = max(0, cap - sum(len(c) + 1 for c in chunks))
    share = remaining // max(1, len(projects))
    omitted = []
    for path, text in projects:
        raw = f"{path}\n{text}".encode()
        piece = raw[:share]
        if len(raw) > share:
            omitted.append(path)
            if len(projects) > 1 and b"\n" in piece[len(path.encode()) + 1 :]:
                piece = piece.rsplit(b"\n", 1)[0]
        if piece:
            chunks.append(piece.decode(errors="ignore").encode())
    data = b"\n".join(chunks)
    return {
        "text": data[:cap].decode(errors="ignore"),
        "truncated": bool(omitted or len(data) > cap),
        "shortened": omitted,
        "open_requests": len(board),
    }
