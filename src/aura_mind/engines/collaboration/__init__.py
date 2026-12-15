from ...core.vault import notes


def requests():
    return [
        {"path": p, "request": line}
        for p, text in notes()
        if p.startswith("board/")
        for line in text.splitlines()
        if line.startswith("- [ ]")
    ]
