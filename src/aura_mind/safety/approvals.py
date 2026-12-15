def inspect(expected, current, selected=False, authorized=False):
    if not expected or expected != current:
        return "stale or missing evidence"
    if not selected or not authorized:
        return "awaiting authorization"
    return "preview only"
