def preview(before, after, current):
    if None in (before, after, current):
        return "manual review"
    if current == before:
        return "unchanged"
    return "restore candidate" if current == after else "conflict"
