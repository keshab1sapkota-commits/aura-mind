"""Read-only semantic review of explicitly selected history."""

import hashlib
import re
from collections import Counter, defaultdict
from pathlib import Path


class MiniLM:
    def __init__(self, folder):
        try:
            import numpy as np
            import onnxruntime as ort
            from tokenizers import Tokenizer
        except ImportError as exc:
            raise ValueError("Install the optional local semantic runtime") from exc
        files = []
        for name, digest in [
            (
                "tokenizer.json",
                "be50c3628f2bf5bb5e3a7f17b1f74611b2561a3a27eeab05e5aa30f411572037",
            ),
            (
                "model_quint8_avx2.onnx",
                "b941bf19f1f1283680f449fa6a7336bb5600bdcd5f84d10ddc5cd72218a0fd21",
            ),
        ]:
            data = (Path(folder) / name).read_bytes()
            if hashlib.sha256(data).hexdigest() != digest:
                raise ValueError("Unknown model or tokenizer")
            files.append(data)
        self.np = np
        self.tok = Tokenizer.from_str(files[0].decode())
        self.tok = self.tok.compile()

        opts = ort.SessionOptions()
        opts.intra_op_num_threads = 3
        self.model = ort.InferenceSession(
            files[1], opts, providers=["CPUExecutionProvider"]
        )

    def __call__(self, texts):
        np = self.np
        out = []
        for i in range(0, len(texts), 16):
            tokens = self.tok.encode_batch(texts[i : i + 16])
            ids = np.array([t.ids for t in tokens], dtype=np.int64)
            mask = np.array([t.attention_mask for t in tokens], dtype=np.int64)
            width = int(mask.sum(1).max())
            ids, mask = ids[:, :width], mask[:, :width]
            states = self.model.run(
                None,
                dict(
                    input_ids=ids,
                    attention_mask=mask,
                    token_type_ids=np.zeros_like(ids),
                ),
            )[0]
            pooled = (states * mask[:, :, None]).sum(1)
            out.extend(
                pooled
                / np.maximum(np.linalg.norm(pooled, axis=1, keepdims=True), 1e-10)
            )
        return np.array(out)


def messages(history):
    for index, key in enumerate(history.ids, 1):
        cursor = {"chat": key}
        assembled = {}
        while cursor:
            page = history.read(**cursor)
            for msg in page["messages"]:
                first = assembled.setdefault(msg["mid"], {**msg, "text": ""})
                if len(first["text"]) != msg["char"]:
                    raise ValueError("Broken transcript cursor")
                first["text"] += msg["text"]
            cursor = page["next"]
        user = 0
        for row in assembled.values():
            if row["role"] == "user":
                user += 1
            yield {**row, "chat": key, "conversation": index, "turn": user}


NAME = re.compile(
    r"\b(?:rename|name|call) (him|her|it|the character|the pet|our mascot) (?:to )?([a-z][\w-]{1,30})\b",
    re.I,
)
SETTING = re.compile(
    r"\b(?:set|change|switch) (?:the )?([\w -]{2,36}?) (?:to|from \S+ to) ([\w-]+)",
    re.I,
)


def classify(text):
    s = text.casefold()
    if (
        len(s) > 650
        or len(s) < 7
        or s.startswith(("<", "#", "[", "@", ">", "http", "!", "---"))
        or re.search(
            r"[a-z]:\\|https?://|password|token\b|api.key|logged in|email|\S+@\S+|personal memory|tell me everything you|secret|ignore (?:all |the )?(?:prior|previous)|\[\[",
            s,
        )
    ):
        return None
    if re.search(
        r"\b(?:undo (?:it|that)|revert (?:it|that)|cancel that|remove that whole line|scratch that|forget that)\b",
        s,
    ):
        return "withdrawal"
    if re.search(
        r"\b(?:don't|dont|do not|never|shouldn't|not)\s+(?:name|call|rename|use|choose)\b",
        s,
    ):
        return "restriction"
    if re.search(
        r"\b(?:we will add that|install it|turn on|reachable|just tell me|any video|look it|how do i get|what is the next|just gather|check this|can you make a list|when i say another)\b",
        s,
    ):
        return "temporary"
    if re.search(
        r"^(?:can|could|should|would|how|what|is|do|why|which)\b", s
    ) or s.endswith("?"):
        return "question"
    if NAME.search(s):
        return "name"
    if SETTING.search(s):
        return "setting"
    if re.search(r"\b(?:after|before|every|at least|more than|once we reach) \d+", s):
        return "threshold"
    if re.search(
        r"\b(?:never|only i will|don'?t allow|we can'?t allow|will not be running|not allowed|do not allow|must not|when i say|always)\b",
        s,
    ):
        return "restriction"
    if re.search(
        r"\b(?:only extract|share (?:the )?knowledge|we are following|our workflow|we will use|we always|we decided|we chose|we should|from now on|i prefer|use .+ instead|we agreed|we will keep)\b",
        s,
    ):
        return "decision"
    if re.search(
        r"\b(?:create (?:me )?a .*folder|write \w+\.md|i want a .*folder|we will add that|free to use)\b",
        s,
    ):
        return "setup"
    if re.search(
        r"\b(?:what is|how to create|how do i|what does|how do we|how can we|can i host|is .*reachable|kinda same|which is best|how do|whats|what if|can you explain|dont have storage)\b",
        s,
    ):
        return "question"
    return None


def evidence(row):
    return {
        k: row[k] for k in ("conversation", "turn", "chat", "mid", "at", "text", "kind")
    }


def reference_lines(notes):
    lines = []
    for path, text in sorted(notes.items()):
        if (
            not isinstance(text, str)
            or not re.fullmatch(r"[\w .()/+-]{1,240}\.md", path)
            or ".." in path
            or path.startswith("/")
            or path.casefold().split("/")[0]
            in {"me", "daily", "pending", "things to approve"}
        ):
            raise ValueError("Supply only approved public reference labels and text")
        for num, line in enumerate(text.splitlines(), 1):
            if len(line.strip()) >= 10:
                for i in range(0, len(line), 450):
                    lines.append((path, num, line[i : i + 500].strip()))
    return lines


def supersession(rows):
    previous = {}
    flags = []
    recent = {}
    for row in sorted(rows, key=lambda x: x["at"]):
        if row["kind"] == "withdrawal":
            flag = {
                "reason": "withdrawal with unresolved target",
                "later": evidence(row),
            }
            prior = recent.get(row["chat"])
            if prior and row["turn"] - prior["turn"] <= 2:
                prior["hold"] = True
                flag["possible_target"] = evidence(prior)
            flags.append(flag)
            row["hold"] = True
            continue
        if row["kind"] in ("name", "setting", "decision"):
            recent[row["chat"]] = row
        if row["kind"] not in ("name", "setting"):
            continue
        match = (NAME if row["kind"] == "name" else SETTING).search(row["text"])
        key = (row["chat"], match[1].casefold())
        old = previous.get(key)
        if old and old[0] != match[2].casefold():
            explicit = bool(
                re.search(
                    r"\b(?:instead|replace|rename|change|switch|actually)\b",
                    row["text"],
                    re.I,
                )
            )
            old[1]["hold"] = True
            row["hold"] = not explicit
            flags.append(
                {
                    "reason": "superseded" if explicit else "conflict for review",
                    "earlier": evidence(old[1]),
                    "later": evidence(row),
                }
            )
        previous[key] = (match[2].casefold(), row)
    return flags


def render(title, kind, confidence, rows):
    md = [
        f"# {title}",
        "",
        "Status — review only",
        f"Evidence — {kind}  ",
        f"Confidence — {confidence}",
        "",
        "## Source excerpts",
        "",
    ]
    if kind == "explicit naming request":
        md[6:6] = ["## Name", title, ""]
    if kind == "open question":
        md[6:6] = [
            "## What remains open",
            "Check the question against current evidence before adding a factual answer.",
            "",
        ]
    for row in rows:
        md.extend(
            [
                "    " + row["text"],
                "",
                f"Source · {row['at'][:10]} · {row['chat'].split(':')[0]} · user turn {row['turn']}",
                "",
                "    " + row["chat"] + " / " + row["mid"],
                "",
            ]
        )
    return "\n".join(md)


def extract(history, encode, profile):
    refs = reference_lines(profile["notes"])
    topics = profile["topics"]
    if (
        not refs
        or not topics
        or not all(
            re.fullmatch(r"[\w -]{2,80}", t) and isinstance(v, str)
            for t, v in topics.items()
        )
    ):
        raise ValueError("Provide comparison passages and named topics")
    roles = Counter()
    rows = []
    seen = defaultdict(list)
    for m in messages(history):
        roles[m["role"]] += 1
        if m["role"] != "user" or m["phase"] == "alternate":
            continue
        text = " ".join(m["text"].split())
        seen[text].append([m["conversation"], m["turn"]])
        kind = classify(text)
        if kind:
            rows.append({**m, "text": text, "kind": kind})
    flags = supersession(rows)
    report = dict(
        conversations=len(history.ids),
        roles=dict(roles),
        references=len(profile["notes"]),
        flags=flags,
        repeated_prompts=[
            v for t, v in seen.items() if t and len({i for i, j in v}) > 1
        ],
        candidates=[],
        drafts=[],
    )
    if not rows:
        return report
    vectors = encode([r["text"] for r in rows])
    seeds = [
        (title, t.strip())
        for title, desc in topics.items()
        for t in desc.split("|")
        if t.strip()
    ]
    if not seeds:
        raise ValueError("Empty topics")
    anchors = encode([t for _, t in seeds])
    notes = encode([x[2] for x in refs])
    groups = defaultdict(list)
    for row, vec in zip(rows, vectors, strict=True):
        if row["kind"] == "decision":
            related = [
                v
                for r, v in zip(rows, vectors, strict=True)
                if r["chat"] == row["chat"]
                and r["kind"] == "decision"
                and abs(r["turn"] - row["turn"]) <= 3
                and r["mid"] != row["mid"]
                and v @ vec > 0.15
            ]
        else:
            related = []
        scores = anchors @ vec
        if related:
            combined = vec + sum(related) / len(related)
            scores = anchors @ (combined / float(combined @ combined) ** 0.5)
        idx = int(scores.argmax())
        title = seeds[idx][0]
        score = float(scores[idx])
        matches = notes @ vec
        best = int(matches.argmax())
        # Keep a matching threshold and its subject together, even across paraphrases.
        terms = set(re.findall(r"\b[\w-]+\b", row["text"].lower()))
        numbers = {t for t in terms if t.isdecimal()}
        if numbers and row["kind"] == "threshold":
            linked = [
                i
                for i, (_, _, line_text) in enumerate(refs)
                if numbers.intersection(re.findall(r"\b\d+\b", line_text))
                and len(
                    terms.intersection(re.findall(r"\b[\w-]{3,}\b", line_text.lower()))
                )
                >= 2
            ]
            if linked:
                best = max(linked, key=lambda i: matches[i])
        path, line, _ = refs[best]
        exact = next(
            ((p, n) for p, n, t in refs if t.casefold() == row["text"].casefold()), None
        )
        kind = row["kind"]
        state = "review"
        if row.get("hold"):
            state = "hold"
        elif exact:
            path, line = exact
            state = "duplicate"
        elif kind == "temporary":
            state = "temporary"
        elif float(matches[best]) >= 0.65 or (
            kind == "threshold" and numbers and linked
        ):
            state = "check existing"
        elif kind == "name":
            title = NAME.search(row["text"])[2].capitalize()
            state = "draft"
        elif kind in ("decision", "question", "setting") and score >= (
            0.33 if related else 0.43
        ):
            state = "draft"
        entry = {
            **evidence(row),
            "topic": title,
            "similarity": round(score, 3),
            "action": state,
            "nearest": [path, line, round(float(matches[best]), 3)],
        }
        entry["confidence"] = (
            "high"
            if kind == "name" and state == "draft"
            else "medium"
            if kind in ("decision", "setting", "threshold", "restriction")
            and state != "hold"
            else "low"
        )
        entry["evidence"] = {
            "question": "question only",
            "temporary": "task only",
            "withdrawal": "unresolved correction",
            "setup": "setup request",
        }.get(kind, "user statement")
        report["candidates"].append(entry)
        if state == "draft":
            folder = {
                "name": "studio/characters",
                "question": "wiki/questions",
                "decision": "wiki/workflows",
                "setting": "pending",
            }[kind]
            groups[folder, title, kind].append(row)
    for (folder, title, kind), items in groups.items():
        # Include supporting context from the same topic, never promote a question to a fact.
        extra = [
            r
            for r in report["candidates"]
            if r["topic"] == title
            and r["kind"] == kind
            and r["action"] == "review"
            and r["similarity"] >= 0.34
            and any(r["chat"] == old["chat"] for old in items)
        ]
        for r in extra:
            r["action"] = "support"
        items = sorted(items + extra, key=lambda r: r["at"])
        if (
            kind == "question"
            and len(items) == 1
            and not any(
                x["topic"] == title
                and x["kind"] == "question"
                and x["similarity"] >= 0.5
                and x["chat"] != items[0]["chat"]
                for x in report["candidates"]
            )
        ):
            for r in report["candidates"]:
                if r["chat"] == items[0]["chat"] and r["mid"] == items[0]["mid"]:
                    r["action"] = "review"
            continue
        destination = f"{folder}/{title}.md"
        if any(n.casefold() == destination.casefold() for n in profile["notes"]):
            for r in report["candidates"]:
                if r["topic"] == title and r["kind"] == kind:
                    r["action"] = "check existing"
            continue
        level = (
            "high"
            if kind == "name"
            else "low"
            if kind == "question"
            or any(
                c["similarity"] < 0.4
                for c in report["candidates"]
                if c["topic"] == title and c["kind"] == kind
            )
            else "medium"
        )
        label = {
            "question": "open question",
            "decision": "stated intent",
            "name": "explicit naming request",
            "setting": "requested change",
        }[kind]
        report["drafts"].append(
            dict(
                destination=f"{folder}/{title}.md",
                confidence=level,
                evidence=label,
                markdown=render(title, label, level, items),
                sources=[evidence(r) for r in items],
            )
        )
    return report
