from ...core.config import settings
from ...core.vault import notes


def briefing():
    body = "\n".join(
        f"{p}\n{v.strip()}" for p, v in notes() if p.startswith(("projects/", "board/"))
    )
    cap = settings()["context_bytes"]
    return {
        "text": body.encode()[:cap].decode(errors="ignore"),
        "truncated": len(body.encode()) > cap,
    }
