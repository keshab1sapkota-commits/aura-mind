"""Pure functions for the fictional room. No access to files or agent state."""

import json
import re

# Preserve scope and unit roles even when the sentence puts the amount first.
_SCOPE = r"(?P<scope>[a-z]+)"
_OBJECT = r"(?P<object>[a-z]+)"
_AMOUNT = r"(?P<number>[0-9]+) (?P<material>[a-z]+)"
_VERB = r"(?:requires|needs|uses)"
_EACH = r"(?:every|each)"
_QUANTITIES = [
    re.compile(pattern)
    for pattern in (
        rf"{_EACH} {_SCOPE} {_OBJECT} {_VERB} {_AMOUNT}",
        rf"{_EACH} {_OBJECT} (?:in|of) (?:the )?{_SCOPE}(?: project)? {_VERB} {_AMOUNT}",
        rf"(?:the )?{_SCOPE}(?: project)? {_VERB} {_AMOUNT} (?:per|for {_EACH}) {_OBJECT}",
        rf"(?:for|in) {_SCOPE}, {_EACH} {_OBJECT} {_VERB} {_AMOUNT}",
        rf"{_AMOUNT} (?:are required |are needed )?(?:per|for {_EACH}) {_SCOPE} {_OBJECT}",
    )
]


def claim_key(text):
    """Match literal text or a conservative per-unit quantity grammar."""
    text = " ".join(text.split()).removesuffix(".")
    for pattern in _QUANTITIES:
        match = pattern.fullmatch(text.casefold())
        if match:
            return (
                "quantity",
                match["scope"],
                match["object"],
                match["number"],
                match["material"],
            )
    return ("literal", text)


def ranked(memories, query, limit, offset, history):
    if (
        type(limit) is not int
        or not 1 <= limit <= 50
        or type(offset) is not int
        or offset < 0
    ):
        raise ValueError("Use a limit of 1–50 and a nonnegative offset")
    phrase = query.casefold().strip()
    keys = set(re.findall(r"\w+", phrase))
    if not keys:
        return []
    hits = []
    for m in memories:
        if not history and "superseded_by" in m:
            continue
        claim = m["claim"].casefold()
        source = m["source"].casefold()
        if any(key not in claim and key not in source for key in keys):
            continue
        words = set(re.findall(r"\w+", claim + " " + source))
        exact = phrase in claim or phrase in source
        if not keys.issubset(words) and not (
            exact and len(keys) == 1 and phrase.isalpha()
        ):
            continue
        score = (
            "superseded_by" not in m,
            phrase == claim,
            exact,
            len(keys.intersection(words)),
            m["proposal"],
        )
        hits.append((score, m))
    hits.sort(reverse=True, key=lambda pair: pair[0])
    return [m for _, m in hits[offset : offset + limit]]


def compact(state, budget):
    """Conservative upper bound for byte-tokenized compact JSON."""
    if type(budget) is not int or not 256 <= budget <= 65536:
        raise ValueError("Budget must be between 256 and 65536")

    def fits(obj):
        return (
            len(json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode())
            <= budget
        )

    if fits(state):
        return state
    original = state["handoff"]
    handoff = {"completed": []}
    tasks = []
    out = {
        "revision": state["revision"],
        "truncated": True,
        "handoff": handoff,
        "open": tasks,
        "open_count": len(state["open"]),
    }
    for t in state["open"]:
        tasks.append({"id": t["id"], "receiver": t["receiver"]})
        if not fits(out):
            tasks.pop()
            break

    def add(target, key, text):
        target[key] = text
        if fits(out):
            return
        target[key] = text[:40] + "…"
        if not fits(out):
            del target[key]

    for key in ("blocker", "next_step"):
        if key in original:
            add(handoff, key, original[key])
    for step in reversed(original["completed"][-2:]):
        handoff["completed"].insert(0, step)
        if not fits(out):
            handoff["completed"].pop(0)
            break
    for task, source in zip(tasks, state["open"]):
        add(task, "request", source["request"])
    return out
