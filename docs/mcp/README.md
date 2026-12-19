# Local MCP

Launch the installed aura-mcp executable over stdio. It opens no listener and uses no separate background service. Run installer/configure.ps1 to print a sample entry.

| Tool | Input | Result |
|---|---|---|
| aura_status | none | Active lab mode |
| aura_search | query, optional limit | Up to ten candidate lines |
| aura_read | path | Eligible synthetic note |
| aura_expand | none | Simple lab link edges |
| aura_context | optional project | Open requests and a bounded briefing filtered by project filename |
| aura_crew_read | optional receiver | Open tasks with assignment, source and line number |
| aura_analyze | skill, payload | [Read-only evidence checks](../analysis.md) with schemas at `aura://analysis/{skill}` |
| aura_health | none | Coverage and unresolved simple links |

The resource `aura://skills` lists skills. The prompt `workflow` accepts a short name such as `crew`. The default server has no write tools.

The separate [team lab](../team-lab.md) uses `aura-mcp --team ROOM` and exposes only six room operations. It cannot approve memories.
