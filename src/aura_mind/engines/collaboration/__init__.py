import re

from ...core.vault import notes

HEADING = re.compile(r"#+\s+For\s+(.+?)(?:\s+from\s+(.+))?$", re.I)


def _agent(label):
    return re.sub(r"[\s_-]+", "", label.casefold())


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
            author = re.match(
                r"[-*+]\s+\[ \]\s+(?:\d{4}-\d\d-\d\d\s+)?([\w -]{1,48}):\s+", line
            )
            if receiver and _agent(target or "") != _agent(receiver):
                continue
            items.append(
                {
                    "path": path,
                    "line": number,
                    "request": line,
                    "receiver": target,
                    "sender": author[1].strip() if author else sender,
                }
            )
    return items
