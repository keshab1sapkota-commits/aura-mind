"""Read-only checks on explicit synthetic records. No tools execute source text."""

from graphlib import TopologicalSorter
from typing import Annotated, Literal

from pydantic import Field

from .evaluation import Input, Suite, Text

Day = Annotated[int, Field(ge=1, le=10000)]
Rating = Annotated[int, Field(ge=1, le=5)]


class Record(Input):
    id: Text


def by_id(rows):
    index = {r.id: r for r in rows}
    if len(index) != len(rows):
        raise ValueError("Repeated record ID")
    return index


class Step(Record):
    after: list[Text] = Field(default_factory=list, max_length=64)
    status: Literal["passed", "failed", "pending"] = "pending"


class Workflow(Input):
    steps: list[Step] = Field(min_length=1, max_length=256)

    def run(self):
        steps = by_id(self.steps)
        if any(dep not in steps for step in self.steps for dep in step.after):
            raise ValueError("Unknown prerequisite")
        order = list(
            TopologicalSorter({k: s.after for k, s in steps.items()}).static_order()
        )
        stop = next((k for k in order if steps[k].status != "passed"), None)
        return dict(
            order=order, stop_at=stop, status=steps[stop].status if stop else "complete"
        )


class Argument(Record):
    side: Literal["for", "against", "unknown"]
    priority: Rating
    strength: Rating


class Challenge(Input):
    arguments: list[Argument] = Field(min_length=1, max_length=256)

    def run(self):
        by_id(self.arguments)
        ranked = sorted(
            self.arguments, key=lambda a: (a.priority, a.strength), reverse=True
        )
        return {
            side: [a.id for a in ranked if a.side == side]
            for side in ("for", "against", "unknown")
        }


class Entry(Record):
    event: Text
    amount: int | None = None


class Compress(Input):
    entries: list[Entry] = Field(min_length=1, max_length=1000)

    def run(self):
        by_id(self.entries)
        sources = {}
        amounts = {}
        for e in self.entries:
            sources.setdefault(e.event, []).append(e.id)
            if e.amount is not None:
                amounts.setdefault(e.event, set()).add(e.amount)
        conflicts = [k for k, v in amounts.items() if len(v) > 1]
        return dict(
            sources=sources,
            conflicts=conflicts,
            unpriced=[k for k in sources if k not in amounts],
            known_total=None
            if conflicts or not amounts
            else sum(sum(v) for v in amounts.values()),
        )


class Item(Record):
    page: Day
    kind: Literal["new", "revised", "repeat", "task"]


class Ingest(Input):
    source: Text
    version: Text
    pages: Day
    read_pages: list[Day] = Field(max_length=10000)
    items: list[Item] = Field(max_length=1000)

    def run(self):
        by_id(self.items)
        read = set(self.read_pages)
        if any(n > self.pages for n in read) or any(
            i.page not in read for i in self.items
        ):
            raise ValueError("Item or page outside reported coverage")
        return dict(
            source=self.source,
            version=self.version,
            unread_pages=sorted(set(range(1, self.pages + 1)) - read),
            proposals=[i.id for i in self.items if i.kind in ("new", "revised")],
            repeats=[i.id for i in self.items if i.kind == "repeat"],
            tasks=[i.id for i in self.items if i.kind == "task"],
        )


class Observation(Input):
    event: Text
    day: Day
    outcome: Literal["success", "failure"]


class Learn(Input):
    days: Day
    observations: list[Observation] = Field(max_length=1000)

    def run(self):
        events = {}
        counts = {}
        seen = set()
        for row in self.observations:
            if row.day > self.days:
                raise ValueError("Day outside review period")
            seen.add(row.day)
            counts[row.event] = counts.get(row.event, 0) + 1
            events.setdefault(row.event, set()).add(row.outcome)
        return dict(
            repeated={key: n for key, n in counts.items() if n > 1},
            missing_days=sorted(set(range(1, self.days + 1)) - seen),
            failures=[k for k, v in events.items() if v == {"failure"}],
            successes=[k for k, v in events.items() if v == {"success"}],
            conflicts=[k for k, v in events.items() if len(v) > 1],
        )


class Claim(Record):
    value: Text
    kind: Literal["primary", "copy", "speculation"]
    replaces: Text | None = None


class Research(Input):
    claims: list[Claim] = Field(min_length=1, max_length=1000)

    def run(self):
        index = by_id(self.claims)
        obsolete = set()
        for c in self.claims:
            if c.replaces:
                if (
                    c.kind != "primary"
                    or c.replaces not in index
                    or index[c.replaces].kind != "primary"
                ):
                    raise ValueError("Replacement requires primary observations")
                obsolete.add(c.replaces)
        list(
            TopologicalSorter(
                {c.id: [c.replaces] if c.replaces else [] for c in self.claims}
            ).static_order()
        )
        support = {}
        for c in self.claims:
            if c.kind == "primary" and c.id not in obsolete:
                support.setdefault(c.value, []).append(c.id)
        return dict(
            support=support,
            obsolete=sorted(obsolete),
            excluded=[c.id for c in self.claims if c.kind != "primary"],
        )


HELPERS = dict(
    workflow=Workflow,
    challenge=Challenge,
    compress=Compress,
    ingest=Ingest,
    learn=Learn,
    research=Research,
    evaluate=Suite,
)


def analyze(skill: str, payload: dict) -> dict:
    if skill not in HELPERS:
        raise ValueError("Unknown analysis skill")
    return HELPERS[skill].model_validate(payload).run()
