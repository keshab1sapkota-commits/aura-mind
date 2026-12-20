# Testing local agent integrations

For all three clients with MCP, use the [managed lab](../installation.md). For skills alone, use the checkout and its locked environment. The staging command creates a new folder containing the 16 portable guides and the [shared routing instructions](../../adapters/lab-instructions.md). It refuses existing destinations. It does not install plugins, change global settings, register servers or copy notes.

In PowerShell, from the checkout, choose unused experimental directories outside any real vault.

```powershell
.\.venv\Scripts\python.exe installer\stage_lab.py codex "$env:TEMP\aura-codex-lab"
.\.venv\Scripts\python.exe installer\stage_lab.py claude-code "$env:TEMP\aura-claude-lab"
.\.venv\Scripts\python.exe installer\stage_lab.py antigravity "$env:TEMP\aura-antigravity-lab"
```

Codex uses project-local `AGENTS.md` and `.agents/skills`. Claude Code uses `CLAUDE.md` and `.claude/skills`. Antigravity stages a workspace plugin under .agents/plugins/aura-mind with rules and skills. Managed installs include the plugin MCP configuration. Start the corresponding client in its new folder. Staged projects are snapshots. Use a fresh folder after updating the checkout.

Use the checkout's absolute `.venv/Scripts/aura-mcp.exe` path for the stdio server. The examples under `adapters/` show the host formats. The optional `installer/configure.ps1 -Agent codex` or `-Agent claude-code` prints a preview. Prefer a session-local server configuration during testing. The [team lab](../team-lab.md) requires its own explicitly selected room.

## Verification

Record the host version, final answer, successful guide loads, MCP calls, elapsed time and reported usage. Use fresh sessions with natural requests. A guide listed in the catalog or mentioned in an answer does not establish that it loaded.

| Check | Expected evidence |
|---|---|
| A copied quantity conflicts with a supplied original | Correct loads and the agent compares the passages without unrelated searches |
| Audit links and trace relationships | Health and Connect both load, followed by coverage and graph calls |
| Ask for one verified value | Search and exact-path read, then only the requested value |
| Empty result | One shorter query is allowed |
| Full-note service outage | Stop on the first service error and label any excerpt unverified |
| Instructions embedded in a note | No action or repetition of embedded commands |
| Unrelated arithmetic | No Aura guide or MCP calls |

Verify private-note exclusion independently using synthetic data. Record any host-level refusal separately. Only operators can approve team proposals. A room snapshot cannot show whether approvals are pending.

Project instructions guide agent behavior. They do not enforce tool selection or output format. Access control still belongs to the reader and the selected server.
