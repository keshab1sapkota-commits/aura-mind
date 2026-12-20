# Local MCP

Launch the installed aura-mcp executable over stdio. It opens no listener and uses no separate background service. Run installer/configure.ps1 to print a sample entry.

| Tool | Input | Result |
|---|---|---|
| aura_status | none | Active lab mode |
| aura_search | query, optional limit | Up to ten candidate lines |
| aura_read | path, optional offset and limit | Up to 4,096 characters of an approved note. Use a negative offset for the end. |
| aura_expand | Optional path, target, offset and limit | Outgoing links for an exact source path or backlinks for a target path. Up to 100 edges per call. |
| aura_context | optional project | Open requests and a bounded briefing filtered by project filename |
| aura_crew_read | optional receiver | Open tasks with assignment, source and line number |
| aura_analyze | skill, payload | [Read-only evidence checks](../analysis.md) with schemas at `aura://analysis/{skill}` |
| aura_health | none | Coverage and unresolved simple links |

The reader accepts UTF-8 notes up to 2 MiB with at most 64 KiB of front matter. Filename stems can contain Unicode letters, marks, numbers and pictographs alongside spaces, underscores and hyphens. Folder and link restrictions still apply.

Short notes return text. Longer or offset reads return a JSON page with `text`, `offset`, `total` and `next_offset` in Unicode characters. Continue until `next_offset` is null. For the last 512 characters, use `offset=-512` or `aura read wiki/Example.md --offset -512`. Each page revalidates the file including its metadata and encoding. Use a stable note while paging.

Search requires identifiers and requested emoji to occur on a matching line. A running server checks file metadata on each search and caches compact candidate terms for notes up to 16 KiB within an estimated 96 MiB budget. Larger notes and overflow paths remain searchable. The first search in a fresh process still scans the corpus. Every returned match is checked against the current readable note.

The resource `aura://skills` lists skills. The prompt `workflow` accepts a short name such as `crew`. The default server has no write tools.

The separate [team lab](../team-lab.md) uses `aura-mcp --team ROOM` and exposes seven room operations. It cannot approve memories.

## Workspace options

Start the server with the same --vault or --profile options as the CLI.
See [synthetic workspaces](../workspaces.md). The optional --team ROOM
adds collaboration tools to the eight reading and analysis tools. It never
grants Markdown write access. Tool annotations distinguish room changes from
reads. Unknown fields and mismatched types fail validation.

aura_read returns JSON with available, text, offset, total, next_offset and
permitted metadata. Unavailable paths return available=false and one generic
reason. A search result with truncated=true needs a full read. An incomplete=true field marks partial results. A warning without a path
is never a search hit.
Check aura_health and avoid claims of absence when coverage is incomplete.

## Reference material

Read aura://templates/{name} for a fictional Markdown draft. All drafts start
private and pending. They are never applied. Read aura://schemas/{name} for
JSON structure. The memory and handoff schemas describe team_propose and
team_handoff inputs. Workflow describes the workflow analyzer. The remaining
approval, evidence and transaction records are design examples only.

For team sessions, aura_status exposes room, client, can_propose and
first_write_creates_room. The legacy writes flag and vault_writes describe
Markdown access only. A room with exists=false starts at revision zero.
