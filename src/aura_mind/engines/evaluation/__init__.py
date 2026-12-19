from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from ..search import search

Text = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=512)
]


class Input(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", hide_input_in_errors=True)


class Case(Input):
    query: Text
    expected: Text | None
    line: int | None = Field(default=None, ge=1)


class Suite(Input):
    cases: list[Case] = Field(min_length=1, max_length=64)
    exclude: list[Text] = Field(default_factory=list, max_length=64)

    def run(self):
        results = []
        excluded = set(self.exclude)
        for case in self.cases:
            if case.expected in excluded or (case.line and case.expected is None):
                raise ValueError("Invalid expected passage")
            hits = search(case.query, 3, exclude=excluded)
            rank = next(
                (
                    i
                    for i, h in enumerate(hits, 1)
                    if h["path"] == case.expected
                    and (case.line is None or case.line == h["line"])
                ),
                None,
            )
            passed = rank is not None if case.expected else not hits
            results.append({**case.model_dump(), "rank": rank, "passed": passed})
        answerable = sum(c.expected is not None for c in self.cases)
        return dict(
            results=results,
            answerable=answerable,
            unknown=len(results) - answerable,
            top1=sum(r["rank"] == 1 for r in results),
            top3=sum(r["rank"] is not None for r in results),
            correct_unknowns=sum(r["passed"] for r in results if r["expected"] is None),
        )


def evaluate():
    return Suite(
        cases=[
            Case(query="Harbor palette", expected="wiki/Harbor.md"),
            Case(query="proof owner", expected="projects/Proof.md"),
            Case(query="review request", expected="board/Requests.md"),
            Case(query="quasar", expected=None),
        ]
    ).run()["results"]
