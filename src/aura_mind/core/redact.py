"""Mask common labeled credentials before indexing or slicing approved text."""

import re

# Keep field names useful for a warning without exposing their values.
_FIELD = re.compile(
    r"""(?ix)
    (?<![a-z0-9])
    (?:password|passwort|पासवर्ड|पासवर्ड्|गोप्यशब्द|passwd|passphrase|api[ _-]?key|access[ _-]?token|
       refresh[ _-]?token|auth[ _-]?token|client[ _-]?secret|secret[ _-]?key|
       authorization|secret(?![ \t]+is[ \t]+[A-Za-z]+[ \t]+[A-Za-z]+\b)|token(?![ \t]+is[ \t]+\d+[ \t]+credits?\b))
    ["'*\x60]*[ \t]*(?::|=|\bis\b)[ \t]*["'*\x60]*
    (?:(?:bearer|basic)[ \t]+)?
    """
)
_BEARER = re.compile(r"(?i)\bbearer[ \t]+[^\s,;]+")
_KEY = re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")
_END = re.compile(r"-----END [A-Z0-9 ]*PRIVATE KEY-----")


_RAW = re.compile(
    r"(?i)(?<![a-z0-9])(?:gh[pousr]_|github_pat_|sk-|xox[baprs]-|AKIA|ASIA(?=[A-Z0-9]{16}))[A-Za-z0-9_.-]{8,}"
    r"|(?<=://)[^/\s@]+:[^/\s@]*@"
    r"|\blogin[ \t]+\S+[ \t]*/[ \t]*[^\s]+"
)


def _mask_fields(line):
    if (
        any(c in line for c in "-_:@/")
        or "akia" in line.casefold()
        or "asia" in line.casefold()
    ):
        line = _RAW.sub("[REDACTED]", line)
    first = _FIELD.search(line)
    if first:
        # Keep independent clauses after a delimiter, never guess where
        # a space-containing password ends inside a clause.
        tail = line[first.end() :]
        # An opening quote may contain delimiters. A trailing clause is
        # retained only after the closing quote or an explicit sentence break.
        quote = line[first.end() - 1]
        if quote in "'\"\x60":
            _, found, suffix = tail.partition(quote)
            rest = suffix if found and "\\" not in tail else ""
        else:
            end = re.search(r";[ \t]+(?=[A-Za-z])", tail)
            rest = tail[end.start() :] if end else ""
        line = (
            line[: first.end()]
            + "[REDACTED]"
            + (rest if not _FIELD.search(rest) else "")
        )
    return _BEARER.sub("Bearer [REDACTED]", line)


def redact(text: str) -> str:
    """Preserve line numbers and public prefixes, including on key block headers."""
    result = []
    inside_key = False
    for line in text.split("\n"):
        start = _KEY.search(line)
        if inside_key or start:
            prefix = "" if inside_key else line[: start.start()]
            inside_key = not _END.search(line, 0 if inside_key else start.end())
            result.append(_mask_fields(prefix) + "[REDACTED]")
        else:
            result.append(_mask_fields(line))
    return "\n".join(result)
