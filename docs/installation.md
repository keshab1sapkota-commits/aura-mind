# Install the lab

## One-command Windows setup for three clients

From a trusted Git checkout with uv and Python 3.11+, choose a new lab outside
any vault. Use the same checkout to manage it. The standalone client CLIs
must already be installed and signed in to run prompts.

```powershell
$Lab = Join-Path $env:TEMP 'Aura Mind practice'
uv run --no-project --python ">=3.11" python installer/lab.py install $Lab
```

This stages 16 skills, instructions and MCP settings for each host under
`$Lab\.aura-mind`. It uses the current committed revision and locked dependencies.
Global registration stays off. Use the launcher for session-local settings,
including Antigravity's ACP connection. Each ask uses the selected AI account.

```powershell
uv run --no-project --python ">=3.11" python installer/lab.py ask $Lab --agent codex --prompt "Verify the Harbor palette"
```

Choose `codex`, `claude-code` or `antigravity`. The Antigravity launcher permits
the eight read-only Aura lab tools for the session. A missing model triggers
one fresh startup attempt before tool activity. If it persists, the launcher
returns an error. Keep prompts fictional.

Close lab sessions before switching versions or moving the lab. Replace
`install` in the setup command with one of these actions.

| Action | Behavior |
|---|---|
| `update` | Install the local Git HEAD or append `--ref <trusted-commit>` to select an available revision. Fetch desired upstream commits separately. |
| `rollback` | Rebuild the previous distinct revision with the current launcher. |
| `status` | Print version and client root. After moving the whole lab, status or ask automatically rebuilds paths at the new location. |
| `repair` | Rebuild the active revision and regenerate client settings. |
| `uninstall` | Move the managed directory into a recoverable `aura-disabled-*` archive inside the lab. Other tools stay in place. |

Builds need the chosen commit and its dependencies available locally or via uv.
The launcher checks the CLI and MCP before publishing a release. Failed builds
leave the previous selection active. Retry an interrupted first install with
`update`. Older environments and archives still occupy disk space.

Where PowerShell scripts are allowed, use `installer/install.ps1 -Lab $Lab`,
`installer/update.ps1 -Lab $Lab` (optionally with `-Ref`, `-Rollback` or `-Repair`)
and `installer/uninstall.ps1 -Lab $Lab`. All support `-WhatIf`.

## CLI-only setup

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
Without -Lab, setup stays local to the checkout and does not stage clients.

## Packaged lab

Run `uv build --wheel` to package the guides and synthetic notes. In a separate
test environment, install the resulting wheel with `uv tool install <wheel-path>`
and run `aura check` and `aura test`. The reader rejects hard-linked notes in
the checkout. For installed, hard-linked samples it verifies the exact path and
SHA-256 digest in the wheel's RECORD before parsing. Keep the checkout for
the helpers and test suite.

## Optional team session

Pass --profile FILE to installer/lab.py install to use an absolute synthetic
workspace profile in all three clients. Keep the profile outside the release.
Pass --team demo to installer/lab.py install to stage a fictional room for
the three hosts. Use --team demo with ask for one session in a read-only
installation. If the selected room does not match the configured room, the
launcher stops. Antigravity's managed workspace stages a plugin manifest,
rules, skills and MCP configuration under .agents/plugins/aura-mind.
The ACP launcher supplies its session configuration directly. Desktop
discovery depends on the client and should be checked in a fresh workspace.

## Optional desktop identity on Windows

By default, unrecognized clients have read-only team access. To opt in for a
specific trusted desktop executable, set AURA_CLIENT_PINS only in the local
server environment to the absolute path of a JSON file outside the repository.
The file maps a client name (antigravity, codex or claude-code) to an object
with path and sha256. Use the exact absolute path of the executable creating
both server pipes and the lowercase SHA-256 digest of that file. Reject
untrusted binaries. Recheck the digest after updates. No identity is accepted
from prompts. A changed binary or unknown process stays read-only. This
identifies a client program on a trusted account and cannot prove user approval.
Other platforms have read-only team MCP access.

Antigravity may cache tool descriptions under ~/.gemini/antigravity-cli/mcp/.
Archiving the lab leaves client-managed caches alone. On Windows with restricted
scripts, use the Python command at the top of this page directly.
