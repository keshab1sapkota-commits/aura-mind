"""Opt-in fictional team rooms. No vault paths, settings or host registration."""

import json
import re
import sqlite3
import stat
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

from .core.redact import redact
from .safety.fingerprints import fingerprint
from .team_views import claim_key, compact, ranked

ROOT = Path.home() / ".aura-mind-lab"
AGENT_ACTIONS = (
    "snapshot",
    "search",
    "assign",
    "complete",
    "handoff",
    "propose",
    "check_summary",
)


class Conflict(ValueError):
    """The caller must inspect current state before retrying."""


def _id(value):
    if not isinstance(value, str) or not re.fullmatch(
        r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,47}", value
    ):
        raise ValueError(
            "Use a short identifier with letters, digits, underscores or hyphens."
        )
    return value


def _check_path(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return
    if (
        stat.S_ISLNK(info.st_mode)
        or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    ):
        raise PermissionError("Linked lab storage is not allowed")
    if path != ROOT and (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1):
        raise PermissionError("Unsafe lab storage")


def _digest(obj):
    return fingerprint(json.dumps(obj, sort_keys=True).encode())


def _state(events):
    tasks = {}
    completed = []
    handoff = {}
    proposals = {}
    dispositions = {}
    for rev, kind, item in events:
        # Keep audit metadata outside the client view and handoff fingerprints.
        item = {
            k: redact(v) if isinstance(v, str) else v
            for k, v in item.items()
            if k != "_audit"
        }
        if kind == "handoff":
            completed.append(item["done"])
            handoff = {k: v for k, v in item.items() if k != "done"}
        elif kind == "assign":
            tasks[item["id"]] = item
        elif kind == "complete":
            tasks[item["id"]] = {**tasks[item["id"]], "reply": item["reply"]}
            completed.append(f"{item['id']}: {item['reply']}")
        elif kind == "propose":
            proposals[rev] = item
        elif kind in ("approve", "reject"):
            dispositions[item["proposal"]] = kind
    state = {
        "revision": len(events),
        "handoff": {**handoff, "completed": completed},
        "open": [t for t in tasks.values() if "reply" not in t],
        "closed": [t for t in tasks.values() if "reply" in t],
    }
    pending = {k: v for k, v in proposals.items() if k not in dispositions}
    memories = [
        {"proposal": k, **v}
        for k, v in proposals.items()
        if dispositions.get(k) == "approve"
    ]
    by_id = {m["proposal"]: m for m in memories}
    for m in memories:
        if "supersedes" in m:
            by_id[m["supersedes"]]["superseded_by"] = m["proposal"]
    return state, pending, memories


class Room:
    def __init__(self, name, *, actor=None, channel="local"):
        self.actor = actor
        self.channel = channel
        self.session = uuid4().hex
        self.name = _id(name).lower()
        self.path = ROOT / f"team-{self.name}.sqlite"

    @contextmanager
    def _transaction(self, write=False):
        _check_path(ROOT)
        ROOT.mkdir(mode=0o700, exist_ok=True)
        for suffix in ("", "-journal", "-wal", "-shm"):
            _check_path(Path(str(self.path) + suffix))
        with closing(
            sqlite3.connect(self.path, timeout=10, isolation_level=None)
        ) as db:
            db.execute("PRAGMA journal_mode=PERSIST")
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            try:
                db.execute(
                    "CREATE TABLE IF NOT EXISTS events(rev INTEGER PRIMARY KEY,kind TEXT NOT NULL,payload TEXT NOT NULL)"
                )
                events = [
                    (r, k, json.loads(v))
                    for r, k, v in db.execute(
                        "SELECT rev,kind,payload FROM events ORDER BY rev"
                    )
                ]
                yield db, _state(events)
                db.commit()
            except BaseException:
                db.rollback()
                raise

    def snapshot(self, receiver: str | None = None, budget: int | None = None) -> dict:
        """Tasks and handoff only. MCP defaults to 4096 bytes. Trust open_count and visible fields even if truncated. Expand only for missing details. Explicit null budget requests full history. Pending approvals are unknown."""
        with self._transaction() as (_, (state, _, _)):
            if receiver:
                agent = _id(receiver).casefold()
                state["open"] = [
                    t for t in state["open"] if t["receiver"].casefold() == agent
                ]
                state["closed"] = [
                    t
                    for t in state["closed"]
                    if agent in (t["sender"].casefold(), t["receiver"].casefold())
                ]
            return state if budget is None else compact(state, budget)

    def check_summary(self, text: str, max_words: int) -> dict:
        """Check the entire final draft against a word limit. Shorten and recheck if over. Never stores the draft."""
        if type(max_words) is not int or max_words < 1:
            raise ValueError("Supply a positive word limit")
        if not isinstance(text, str) or not text.strip():
            raise ValueError("Supply a summary draft")
        words = len(text.split())
        return {
            "words": words,
            "within_limit": words <= max_words,
            "over_by": max(0, words - max_words),
        }

    def search(
        self,
        query: str,
        limit: int = 10,
        offset: int = 0,
        history: bool = False,
        across_scopes: bool = False,
    ) -> list[dict]:
        """Search approved memories by all terms. For personal, project and global preferences set across_scopes=true with a shared topic. It returns partial topic candidates, so verify each scope. Set history for replaced versions."""
        with self._transaction() as (_, (_, _, memories)):
            return ranked(memories, query, limit, offset, history, across_scopes)

    def audit(self):
        """Operator view of committed actions, without claim or reply text."""
        with self._transaction() as (db, _):
            actions = []
            for rev, kind, payload in db.execute(
                "SELECT rev,kind,payload FROM events ORDER BY rev"
            ):
                item = json.loads(payload)
                audit = item.get("_audit", {"channel": "legacy", "actor": None})
                reference = (
                    item.get("source")
                    if kind == "propose"
                    else item.get("evidence")
                    if kind == "handoff"
                    else item.get("id", item.get("proposal"))
                )
                actions.append(
                    {
                        "revision": rev,
                        "event": kind,
                        **audit,
                        "reference": redact(reference)
                        if isinstance(reference, str)
                        else reference,
                    }
                )
            return actions

    def _append(self, db, rev, kind, item):
        item = {
            **item,
            "_audit": {
                "actor": self.actor,
                "channel": self.channel,
                "session": self.session,
                "utc": datetime.now(timezone.utc).isoformat(),
            },
        }
        db.execute("INSERT INTO events VALUES(?,?,?)", (rev, kind, json.dumps(item)))
        return {"revision": rev, "event": kind}

    def _submit(self, revision, kind, supersedes=None, **item):
        if any(
            not isinstance(s, str)
            or not s.strip()
            or len(s) > 2000
            or not s.isprintable()
            for s in item.values()
        ):
            raise ValueError(
                "Each field must be one nonempty printable line of at most 2000 characters"
            )
        for key in ("id", "sender", "receiver", "author"):
            if key in item:
                _id(item[key])
        key = "sender" if kind == "assign" else "author"
        if self.channel == "mcp" and not self.actor:
            raise PermissionError("An identified client is required for team writes")
        if self.actor:
            if item[key].casefold() != self.actor.casefold():
                raise PermissionError(
                    "Sender or author does not match the connected client"
                )
            item[key] = self.actor
        if any(redact(value) != value for value in item.values()):
            raise ValueError("Remove sensitive fields before submitting")
        with self._transaction(True) as (db, (state, pending, memories)):
            if type(revision) is not int or state["revision"] != revision:
                raise Conflict(
                    "Room changed. Read the latest revision and reconcile before retrying."
                )
            if kind == "assign" and any(
                t["id"].casefold() == item["id"].casefold()
                for t in state["open"] + state["closed"]
            ):
                raise ValueError("Task ID already used")
            if kind == "complete":
                task = next((t for t in state["open"] if t["id"] == item["id"]), None)
                if not task:
                    raise ValueError("Task missing or already completed")
                if task["receiver"].casefold() != item["author"].casefold():
                    raise PermissionError(
                        "Only the named receiver may complete this task"
                    )
            if kind == "propose":
                current = {
                    m["proposal"]: m for m in memories if "superseded_by" not in m
                }
                if supersedes is not None:
                    if type(supersedes) is not int or supersedes not in current:
                        raise ValueError(
                            "Replacement requires a current approved proposal ID"
                        )
                    item["supersedes"] = supersedes
                item["evidence"] = _digest(state["handoff"])
                key = claim_key(item["claim"])
                for number, existing in (current | pending).items():
                    if number in pending and existing["evidence"] != item["evidence"]:
                        continue
                    if (
                        existing["source"] == item["source"]
                        and (
                            number in current
                            or existing.get("supersedes") == supersedes
                        )
                        and key == claim_key(existing["claim"])
                    ):
                        return {
                            "revision": revision,
                            "event": "duplicate",
                            "duplicate_of": number,
                            "proposal": number,
                            "status": "pending" if number in pending else "approved",
                        }
            receipt = self._append(db, revision + 1, kind, item)
            if kind == "propose":
                receipt.update(proposal=revision + 1, status="pending")
            return receipt

    def assign(
        self, revision: int, task: str, sender: str, receiver: str, request: str
    ) -> dict:
        """Assign a unique open task at the observed room revision."""
        return self._submit(
            revision,
            "assign",
            id=task,
            sender=sender,
            receiver=receiver,
            request=request,
        )

    def complete(self, revision: int, task: str, author: str, reply: str) -> dict:
        """Close the assigned task and store its reply atomically."""
        return self._submit(revision, "complete", id=task, author=author, reply=reply)

    def handoff(
        self,
        revision: int,
        author: str,
        done: str,
        next_step: str,
        blocker: str,
        evidence: str,
    ) -> dict:
        """Append a completed step and update the next step, blocker and evidence."""
        return self._submit(
            revision,
            "handoff",
            author=author,
            done=done,
            next_step=next_step,
            blocker=blocker,
            evidence=evidence,
        )

    def propose(
        self,
        revision: int,
        author: str,
        claim: str,
        source: str,
        supersedes: int | None = None,
    ) -> dict:
        """Stage a claim for human review. Report proposal and status from this receipt. Use supersedes for replacements. Duplicates return the existing ID and status."""
        return self._submit(
            revision,
            "propose",
            author=author,
            claim=claim,
            source=source,
            supersedes=supersedes,
        )

    def _review(self, state, pending, memories, number):
        if number not in pending:
            raise ValueError("Proposal missing or already reviewed")
        item = pending[number]
        view = {
            "room": self.name,
            "proposal": number,
            **item,
            "handoff": state["handoff"],
            "stale": item["evidence"] != _digest(state["handoff"]),
        }
        if "supersedes" in item:
            old = next(m for m in memories if m["proposal"] == item["supersedes"])
            view["replaces"] = old
            view["stale"] |= "superseded_by" in old
        return {**view, "digest": _digest(view)}

    def review(self, number):
        with self._transaction() as (_, (state, pending, memories)):
            return self._review(state, pending, memories, number)

    def pending(self):
        with self._transaction() as (_, (_, pending, _)):
            return list(pending)

    def _checkpoint_path(self, label):
        return ROOT / f"checkpoint.{self.name}.{_id(label).lower()}.json"

    def checkpoint(self, label):
        """Operator only. Capture one consistent revision without overwriting."""
        path = self._checkpoint_path(label)
        if not self.path.exists():
            raise ValueError("Missing source room")
        with self._transaction() as (db, (state, _, _)):
            events = list(
                db.execute("SELECT rev,kind,payload FROM events ORDER BY rev")
            )
        data = {"format": 1, "room": self.name, "events": events}
        with path.open("x", encoding="utf-8") as f:
            json.dump({"data": data, "digest": _digest(data)}, f)
        return {"checkpoint": path.name, "revision": state["revision"]}

    def restore(self, label, destination):
        """Fork a verified checkpoint into a new room, preserving the original."""
        target = Room(destination)
        if target.name == self.name:
            raise ValueError("Restore requires a new room")
        path = self._checkpoint_path(label)
        _check_path(ROOT)
        _check_path(path)
        bundle = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(bundle, dict) or not isinstance(bundle.get("data"), dict):
            raise ValueError("Invalid checkpoint")
        data = bundle["data"]
        if (
            bundle.get("digest") != _digest(data)
            or data.get("format") != 1
            or data.get("room") != self.name
        ):
            raise ValueError("Damaged or mismatched checkpoint")
        target.path.touch(exist_ok=False)
        with target._transaction(True) as (db, (state, _, _)):
            if state["revision"]:
                raise Conflict("Destination already in use")
            db.executemany("INSERT INTO events VALUES(?,?,?)", data["events"])
            if db.execute("PRAGMA integrity_check").fetchone()[0] != "ok":
                raise ValueError("Database integrity check failed")
        return {"room": target.name, "revision": len(data["events"])}

    def decide(self, number, digest, confirmation):
        """Operator interface only. Never register this method as an agent tool."""
        if confirmation not in (f"approve {number}", f"reject {number}"):
            raise PermissionError("Decision not confirmed")
        kind = confirmation.split()[0]
        with self._transaction(True) as (db, (state, pending, memories)):
            view = self._review(state, pending, memories, number)
            if view["digest"] != digest or (kind == "approve" and view["stale"]):
                raise Conflict(
                    "Evidence changed. Review again and replace stale proposals."
                )
            return self._append(
                db, state["revision"] + 1, kind, {"proposal": number, "digest": digest}
            )
