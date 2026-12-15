# Aura Mind

Shared Obsidian workflows for Codex, Claude Code and Antigravity.

**0.1.0 · Read-only lab** · 16 skill guides · 53 capabilities mapped · 7 MCP tools

Explore a fictional design project through the CLI or a local MCP client. Ask which palette the team chose, trace the supporting note and find the review still waiting on the board.

## Try it on Windows

With Python 3.11+ and uv installed, run these commands from the checkout.

```powershell
.\installer\install.ps1
.\.venv\Scripts\aura.exe briefing
.\.venv\Scripts\aura.exe search "Harbor palette"
.\.venv\Scripts\aura.exe board
```

## Explore

| Area | Available today |
|---|---|
| [16 skills](docs/skills/README.md) | Portable workflow instructions and examples. Run `aura crew` or any skill name to read its guide. |
| [CLI](docs/getting-started.md) | Lab search, note reading, project context, board, links, comparison and checks |
| [MCP](docs/mcp/README.md) | Local stdio tools, skill catalog and workflow prompt |
| [Installation](docs/installation.md) | Locked Python environment and configuration previews for [agent adapters](docs/agents/README.md) |
| [Tests](tests/) | Synthetic fixtures, privacy checks, retrieval cases and an end-to-end MCP session |

The skills describe the complete intended workflow. Automated operations currently cover the lab subset above. Live vault access, persistent writes, indexing, agent registration, approval execution and recovery remain disabled. Never put personal notes in the repository.

[Architecture](docs/architecture.md) · [Roadmap](docs/roadmap.md) · [Safety](SECURITY.md) · [Configuration](config/README.md) · [Troubleshooting](docs/troubleshooting.md) · [References](THIRD_PARTY_NOTICES.md)

## License

Aura Mind is available under the [MIT License](LICENSE.md). See [third-party notices](THIRD_PARTY_NOTICES.md) for design references and attribution.
