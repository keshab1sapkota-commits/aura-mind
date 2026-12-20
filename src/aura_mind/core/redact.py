"""Mask common labeled credentials before indexing or slicing approved text."""

import re

# Keep field names useful for a warning without exposing their values.
_FIELD = re.compile(
    r"""(?ix)
    (?<![a-z0-9])
    (?:password|passwd|passphrase|api[ _-]?key|access[ _-]?token|
       refresh[ _-]?token|auth[ _-]?token|client[ _-]?secret|secret[ _-]?key|
       authorization|secret|token)
    ["'*\x60]*[ \t]*(?::|=|\bis\b)[ \t]*["'*\x60]*
    (?:(?:bearer|basic)[ \t]+)?
    """
)
_BEARER = re.compile(r"(?i)\bbearer[ \t]+[^\s,;]+")
_KEY = re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")
_END = re.compile(r"-----END [A-Z0-9 ]*PRIVATE KEY-----")


def _mask_fields(line):
    fields = _FIELD.finditer(line)
    first = next(fields, None)
    if first:
        head = line[: first.start()] + first.group() + "[REDACTED]"
        line = head + "".join(" " + field.group() + "[REDACTED]" for field in fields)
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
