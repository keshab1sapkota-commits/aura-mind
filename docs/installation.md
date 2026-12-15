# Install the lab

Open PowerShell in a fresh checkout with Python 3.11+ and uv available.
Use a shell where `UV_PROJECT_ENVIRONMENT` is unset so uv uses the checkout's
own `.venv`. These commands work under the Restricted execution policy.
They leave Windows policies, agent settings and your vault alone.

```powershell
uv sync --locked --inexact --link-mode copy
.\.venv\Scripts\aura.exe status
.\.venv\Scripts\aura.exe check
.\.venv\Scripts\aura.exe test
```

Stop if any command fails. Expect 16 guides, three readable notes, two
restricted notes and four passing searches. The health check counts skipped
notes by reason and counts nested folders without scanning inside them.
Zero readable notes gives a failing exit code. Check that the practice files
are intact and that the checkout is readable.

## Optional helpers

Where local scripts are already allowed, `.\installer\install.ps1` runs the
same setup and checks. The `configure.ps1` helper prints sample MCP settings.
You can also read the example in `adapters/<agent>/mcp.example` directly.
Registration is a separate choice. Update and uninstall scripts only show previews.

## Packaged lab

Run `uv build --wheel` to package the guides and synthetic notes. In a separate
test environment, install the resulting wheel with `uv tool install <wheel-path>`
and run `aura check` and `aura test`. The reader rejects hard-linked notes in
the checkout. For installed, hard-linked samples it verifies the exact path and
SHA-256 digest in the wheel's RECORD before parsing. Keep the checkout for
the helpers and test suite.
