# Install the lab

From the repository root in PowerShell with Python 3.11+ and uv available, run `.\installer\install.ps1`. The installer uses the lockfile and creates a project environment. No agent settings are changed.

Use `.\installer\configure.ps1 -Agent codex` to print the sample MCP configuration. The other options are claude-code, antigravity and generic. Registration is a separate choice.

To package the runtime and synthetic data, run `uv build --wheel`. The wheel includes the skill guides. Keep the checkout for the PowerShell helpers and tests. Update and uninstall scripts currently display previews only.

For a separate wheel installation use `uv pip install --link-mode copy dist/aura_mind-0.1.0-py3-none-any.whl` in a fresh virtual environment. The reader rejects hard-linked notes. Run `aura test` after installation to confirm all three approved lab notes are visible.
