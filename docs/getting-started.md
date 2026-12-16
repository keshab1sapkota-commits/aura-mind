# Try the Harbor project

Run these commands from the installed checkout.

```powershell
$Aura = ".\.venv\Scripts\aura.exe"
& $Aura skills
& $Aura crew
& $Aura briefing
& $Aura board
& $Aura board --receiver Claude
& $Aura briefing --project Proof
& $Aura search "Harbor palette"
& $Aura read wiki/Harbor.md
& $Aura compare "Do use this preset" "Do not use this preset"
& $Aura links
& $Aura check
& $Aura test
```

Look for sea green and ivory in the approved passage. Mira owns the proof. The review remains open after reading it. The comparison should return “review meaning”. Search ranks candidate lines by shared terms. It cannot certify the answer by itself.

## Reading the results

The board recognizes headings such as `## For Claude from Codex`. The built-in
Harbor example has an unassigned task, so filtering for Claude returns an empty list.
Use the unfiltered board to include unassigned items. A project filter matches
words in project filenames. The briefing always includes the shared board first.
If truncated, read the board and shortened notes directly before acting.

Any note with a `superseded_by` property is excluded from current results,
including direct reads. The health report counts it separately. Search favors
direct statements over links and recognizes a few owner-related paraphrases.
Weak matches can still occur. Comparison flags some common opposites for
review and never decides whether to merge notes.

Repeated searches in the same process reuse an in-memory term index. Each
result is reread through the privacy checks. Starting a new CLI process rebuilds
the index. If a change preserves file size and timestamps, restart the lab
process to refresh missing matches.
