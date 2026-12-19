# Checking fictional evidence

Use `aura analyze SKILL --schema` to see the JSON input for a helper. Send one object on stdin. MCP clients can read `aura://analysis/SKILL` and call `aura_analyze` with `skill` and `payload`. Both interfaces run the same checks. No helper edits notes, grants approval or executes a proposed step.

## Workflow example in PowerShell

```powershell
'{"steps":[{"id":"release","after":["proof"]},{"id":"proof","status":"failed"}]}' | aura analyze workflow
```

The order is proof then release. Execution must stop at proof. Missing statuses default to pending. For a graph with parallel paths, the helper reports the first unmet check in one valid order. A complete result describes supplied statuses only.

When testing an agent's prose as JSON, give the host a response schema with required fields, types and no additional properties. Validate the response before using it. The helper validates the input records separately.

## Other checks

| Skill | Data supplied by the caller | What the helper checks |
|---|---|---|
| challenge | Arguments with side, priority and strength | Ranks each side by priority then strength, highest first on a 1–5 scale. Equal scores retain input order. |
| compress | Entries with distinct IDs, shared event IDs for copies and optional integer amounts in the same unit | Counts each event once, lists unpriced events and withholds the known total on conflicting amounts. |
| ingest | Source, version, page count, read pages and classified items | Lists uncovered pages, rejects items on unread pages and separates tasks and repeats from new or revised proposals. |
| learn | Period length and observations numbered from day one | Groups copies by event, isolates contradictory outcomes and lists days with no reports. |
| research | Classified claims with exact value strings and optional replacement IDs | Groups current primary sources by value and excludes speculation, copies and superseded claims. |

The agent supplies classifications, dependency IDs and source judgments. These checks cannot establish whether the agent interpreted a document correctly.

## Custom retrieval checks

```powershell
'{"cases":[{"query":"Harbor palette","expected":"wiki/Harbor.md"},{"query":"quasar","expected":null}],"exclude":[]}' | aura analyze evaluate
```

Supply up to 64 questions for the active synthetic fixture. Add a one-based `line` to check a particular passage. List exact lab paths of answer logs under `exclude` to omit them before ranking. No argument changes the lab root. The default `aura test` still runs the four bundled Harbor checks.

Divide top-one and top-three counts by answerable cases. Divide correct unknowns by unknown cases. A null expectation requires zero hits. The CLI exits with 1 on a missed case and 2 on invalid input. Answer support and execution errors require separate evidence.
