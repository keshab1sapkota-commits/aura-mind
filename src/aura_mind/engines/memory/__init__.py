import re

from ..search import tokens


def compare(a, b):
    if a == b:
        return "identical"

    def critical(s):
        return set(
            re.findall(
                r"\b(?:not|never|avoid|always|no|without|before|after|enable|disable|"
                r"allow|forbid|include|exclude|public|private|color|monochrome|"
                r"\w+n['’]t|v?\d+(?:\.\d+)*)\b",
                s.casefold(),
            )
        )

    if critical(a) != critical(b):
        return "review meaning"
    left, right = tokens(a), tokens(b)
    return (
        "review overlap"
        if len(left & right) / max(1, len(left | right)) >= 0.35
        else "review separately"
    )
