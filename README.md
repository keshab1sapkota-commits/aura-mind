# Aura Mind

Shared Obsidian workflows for Codex, Claude Code and Antigravity.

**0.1.1 · Experimental branch** · 16 skill guides · 53 capabilities mapped

Explore a fictional design project through the CLI or a local MCP client. Ask which palette the team chose, trace the supporting note and find the review still waiting on the board.

[Option C](docs/continuity.md) lets Codex and Claude Code share handoffs and review findings in a separate synthetic vault. It writes only inside a new fictional lab.

## Try it on Windows

Use the [one-command managed lab](docs/installation.md) for all three clients and MCP. For CLI-only setup, follow the steps below.

With Python 3.11+ and uv installed, open PowerShell in the checkout. These
commands work even when Windows blocks PowerShell scripts. Use a fresh
checkout with the default uv project environment.

```powershell
uv sync --locked --inexact --link-mode copy
.\.venv\Scripts\aura.exe check
.\.venv\Scripts\aura.exe test
.\.venv\Scripts\aura.exe briefing
.\.venv\Scripts\aura.exe search "Harbor palette"
.\.venv\Scripts\aura.exe board
```

Expect three readable notes and four passing searches. See the
[installation guide](docs/installation.md) for troubleshooting.

## Test an Obsidian layout

Use an [explicit synthetic workspace](docs/workspaces.md) to try nested wiki
notes, project handoffs and a Markdown agent board without moving files.
Use invented data only. Private folders and proposals are outside the reader.
The optional team room adds simulated collaboration in a separate database.

## Explore

The default lab has eight read-only MCP tools. The separate [team lab](docs/team-lab.md)
lets agents work together on fictional tasks in a local SQLite room. It requires
explicit selection and never writes Markdown.

| Area | Available today |
|---|---|
| [16 skills](docs/skills/README.md) | Portable workflow instructions and examples. Run `aura crew` or any skill name to read its guide. |
| [Analysis helpers](docs/analysis.md) | Check structured evidence for six skills and score custom retrieval cases |
| [CLI](docs/getting-started.md) | Lab search, note reading, project context, board, links, comparison and checks |
| [MCP](docs/mcp/README.md) | Local stdio tools, skill catalog and workflow prompt |
| [Installation](docs/installation.md) | Versioned lab installs, rollback and session settings for [agent adapters](docs/agents/README.md) |
| [Tests](tests/) | Synthetic fixtures, privacy checks, retrieval cases and an end-to-end MCP session |

The skills describe the intended workflow. Only the lab subset above is implemented.
Live vault access, global registration and vault recovery remain disabled.
Keep personal data out of both the repository and the team lab.

[Architecture](docs/architecture.md) · [Roadmap](docs/roadmap.md) · [Safety](SECURITY.md) · [Configuration](config/README.md) · [Troubleshooting](docs/troubleshooting.md) · [References](THIRD_PARTY_NOTICES.md)

## License

Aura Mind is available under the [MIT License](LICENSE.md). See [third-party notices](THIRD_PARTY_NOTICES.md) for design references and attribution.
