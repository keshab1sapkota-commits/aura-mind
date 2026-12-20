"""Optional lexical ranking hints from a trusted offline QMD snapshot."""

import re
import sqlite3
import stat
from contextlib import closing
from pathlib import Path

from .privacy import Skipped, _inspect, warn_scan


def snapshot(filename):
    path = Path(filename)
    if not path.is_absolute() or path.anchor.startswith("\\\\"):
        raise ValueError("Choose a local QMD snapshot")
    info = _inspect(path)
    if path.suffix != ".sqlite" or not stat.S_ISREG(info.st_mode) or info.st_nlink != 1:
        raise ValueError("Expected a regular SQLite snapshot")
    return path


def hints(profile, query):
    """Use paths only, never cached note bodies, snippets, or commands."""
    if not profile or not profile.index:
        return {}
    terms = re.findall(r"\w+", query)[:16]
    if not terms:
        return {}
    expression = " OR ".join('"' + term[:64] + '"' for term in terms)
    try:
        index = snapshot(profile.index)
        with closing(
            sqlite3.connect(index.as_uri() + "?mode=ro&immutable=1", uri=True)
        ) as db:
            db.execute("PRAGMA trusted_schema=OFF")
            db.execute("PRAGMA query_only=ON")
            # Bind collection paths exactly; never follow paths from the index.
            roots = {profile.root / p: p for p in ("wiki", "studio", "studio/projects")}
            prefixes = {
                name: roots[Path(path)]
                for name, path in db.execute("SELECT name,path FROM store_collections")
                if Path(path) in roots
            }
            if not prefixes:
                warn_scan()
                return {}
            rows = db.execute(
                """
                SELECT d.collection,d.path FROM documents_fts
                JOIN documents d ON d.id=documents_fts.rowid
                WHERE documents_fts MATCH ? AND d.active=1
                ORDER BY rank LIMIT 100""",
                (expression,),
            )
            return {
                f"{prefixes[name]}/{path}": 100 - i
                for i, (name, path) in enumerate(rows)
                if name in prefixes
            }
    except (sqlite3.Error, OSError, ValueError, TypeError, Skipped):
        warn_scan()
        return {}
