"""Pure functions for the fictional room. No access to files or agent state."""

import json
import re

# Preserve scope and unit roles even when the sentence puts the amount first.
_SCOPE = r"(?P<scope>[a-z]+)"
_OBJECT = r"(?P<object>[a-z]+)"
_DOZENS = {
    word: str(n * 12)
    for n, word in enumerate(
        "one two three four five six seven eight nine ten eleven twelve".split(), 1
    )
}
_DOZENS["a"] = "12"
_COUNT = "|".join(_DOZENS)
_AMOUNT = rf"(?P<number>[0-9]+|(?:{_COUNT}|[0-9]{{1,3}}) dozen) (?P<material>[a-z]+)"
_VERB = r"(?:requires|needs|uses|takes)"
_EACH = r"(?:every|each)"
_QUANTITIES = [
    re.compile(pattern)
    for pattern in (
        rf"(?:a|an|each|every) {_OBJECT} for (?:the )?{_SCOPE}(?: project)? {_VERB} {_AMOUNT}",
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
            number = match["number"]
            if number.endswith(" dozen"):
                count = number.removesuffix(" dozen")
                number = str(12 * int(count)) if count.isdigit() else _DOZENS[count]
            return (
                "quantity",
                match["scope"],
                match["object"],
                number,
                match["material"],
            )
    return ("literal", text.casefold())


def compare_claims(item, memories):
    """Report related decisions; block only explicit conflicts in the same scope."""
    from .engines.memory import compare

    def shape(claim):
        key = claim_key(claim)
        if key[0] == "quantity":
            return key[:3] + key[4:]
        value = re.sub(r"\b(?:do not|not|never|always|avoid|do)\s+", "", claim.lower())
        return re.sub(r"\b\d+(?:\.\d+)?\b", "#", value).rstrip(".")

    related = []
    conflicts = []
    for old in memories:
        if (
            "superseded_by" in old
            or old["proposal"] == item.get("supersedes")
            or old.get("scope") != item.get("scope")
        ):
            continue
        a, b = item["claim"], old["claim"]
        tokens = set(re.findall(r"\w+", a.casefold()))
        other = set(re.findall(r"\w+", b.casefold()))
        if not tokens & other:
            continue
        if (
            shape(a) == shape(b)
            and claim_key(a) != claim_key(b)
            and (compare(a, b) == "review meaning" or claim_key(a)[0] == "quantity")
        ):
            conflicts.append(old["proposal"])
        if len(tokens & other) / len(tokens | other) >= 0.5:
            related.append(old["proposal"])
    return related, conflicts


def scope_matches(keys, claim):
    """Match topic candidates across explicitly labeled scopes, without source-only hits."""
    words = set(re.findall(r"\w+", claim))
    if not words.intersection(
        {"scope", "personal", "global", "project", "task", "agent", "domain", "general"}
    ):
        return set()
    return {
        key for key in keys if key in words or (key.isalpha() and key + "s" in words)
    }


def ranked(memories, query, limit, offset, history, across_scopes=False):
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
    if type(across_scopes) is not bool:
        raise ValueError("Invalid scope flag")
    hits = []
    for m in memories:
        if not history and "superseded_by" in m:
            continue
        claim = m["claim"].casefold()
        source = m["source"].casefold()
        exact = phrase in claim or phrase in source
        if across_scopes:
            matched = scope_matches(keys, claim + (" scope" if m.get("scope") else ""))
            if not matched:
                continue
        else:
            if any(key not in claim and key not in source for key in keys):
                continue
            words = set(re.findall(r"\w+", claim + " " + source))
            matched = keys.intersection(words)
            if matched != keys and not (exact and len(keys) == 1 and phrase.isalpha()):
                continue
        score = (
            "superseded_by" not in m,
            phrase == claim,
            exact,
            len(matched),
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

    def add(target, key, text):
        target[key] = text
        if fits(out):
            return
        target[key] = "[omitted: increase budget]"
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
    if original.get("evidence"):
        add(handoff, "evidence", original["evidence"])
    for t in state["open"]:
        tasks.append({"id": t["id"], "receiver": t["receiver"]})
        if not fits(out):
            tasks.pop()
            break
    for task, source in zip(tasks, state["open"]):
        add(task, "request", source["request"])
    return out
