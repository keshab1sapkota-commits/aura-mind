# Team lab

Choose a unique room for each fictional project. Both agents must select the same room.
The original Markdown lab is separate. Its board and notes never change.

## Try it in PowerShell

Use a fresh name in place of `demo` if you have run this example before.
Each change consumes one revision. Stop on any error and read the snapshot again.

```powershell
$Aura = ".\.venv\Scripts\aura.exe"
$OutputEncoding = [System.Text.UTF8Encoding]::new($false)
& $Aura team demo snapshot
'{"revision":0,"author":"Codex","done":"Cover approved","next_step":"Proof foldout","blocker":"Awaiting wet proof","evidence":"Estimate E2"}' | & $Aura team demo handoff
'{"revision":1,"task":"T41","sender":"Codex","receiver":"Claude","request":"Verify sheets for 15 kits"}' | & $Aura team demo assign
& $Aura team demo snapshot --receiver Claude
'{"revision":2,"task":"T41","author":"Claude","reply":"480 sheets per signed P7"}' | & $Aura team demo complete
'{"revision":3,"author":"Claude","claim":"Lumen needs 32 sheets per kit","source":"Signed P7"}' | & $Aura team demo propose
& $Aura team demo pending
& $Aura team demo review 4
& $Aura team demo search Lumen
```

Only the operator should run review. Inspect the claim, source and handoff.
Type `approve 4` or `reject 4` in the terminal, or press Enter to cancel.
The number is the proposal's creation revision. A changed handoff or completion
makes a pending proposal stale. Reject it and submit a fresh one.
The source is supplied text. The lab cannot validate an external document.

## Agent interface

Start `aura-mcp --team demo` over stdio only for an explicitly requested experiment.
It uses the same fields as the example. No host configuration changes are required.

| Tool | Behavior |
|---|---|
| team_snapshot | Read revision, handoff and task history. Optional receiver filters open tasks and related receipts. |
| team_assign | Post a new unique task. |
| team_complete | Close an existing open task and store its reply in the same transaction. Use its exact ID. |
| team_handoff | Add a completed step and replace next step, blocker and evidence. Earlier completions remain. |
| team_propose | Stage a claim with a source. The tool returns its revision. |
| team_search | Supply a query to match a phrase in approved claims or sources. |

An answer alone does not close a task. Call team_complete once with the reply.
If another writer moved the revision, keep your draft, reread the snapshot
and reconcile the changes. Never retry by blindly incrementing the revision.
Check completed receipts before repeating work. Memory approval is absent from MCP.

## Storage and trust

Rooms reside in `~/.aura-mind-lab/team-ROOM.sqlite` with a persistent SQLite journal.
Room names are case-insensitive, start with a letter or digit and use at most
48 ASCII letters, digits, underscores or hyphens. No arbitrary file paths are accepted.
The first snapshot initializes the room. Keep it local, outside synced folders.
The event history includes unapproved and rejected claims. Only approved beliefs
appear in memory search. A task or handoff is visible immediately as work context.

This is a trusted, single-account experiment. Agent names are labels, not authenticated
identities. The terminal confirmation protects against accidental or piped approvals.
Programs with unrestricted access to the same account can modify local files.
There is no production authorization, encryption layer or vault synchronization.
Use fictional content only. No automatic cleanup or background service runs.
