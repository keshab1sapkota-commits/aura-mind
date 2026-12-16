import re

from ...core.vault import notes

HEADING = re.compile(r"#+\s+For\s+(.+?)(?:\s+from\s+(.+))?$", re.I)


def requests(receiver: str | None = None) -> list[dict]:
    items = []
    for path, text in notes(folders=("board",)):
        target = sender = None
        for number, line in enumerate(text.splitlines(), 1):
            line = line.strip()
            if line.startswith("#"):
                match = HEADING.fullmatch(line)
                target, sender = match.groups() if match else (None, None)
            if not re.match(r"[-*+]\s+\[ \](?:\s|$)", line):
                continue
            if receiver and (target or "").casefold() != receiver.strip().casefold():
                continue
            items.append(
                {
                    "path": path,
                    "line": number,
                    "request": line,
                    "receiver": target,
                    "sender": sender,
                }
            )
    return items
