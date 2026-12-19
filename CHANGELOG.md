# Changes

## Unreleased · Team lab

Added reviewed memory replacements, history, duplicate checks, paginated
search, compact snapshots and checkpoint restoration into a new room.
The team MCP server now rejects unexpected fields and type coercion.

Added opt-in fictional rooms with revision checks, structured handoffs, task completion receipts, and operator-reviewed memory proposals. The default CLI and MCP lab remain read-only.

## 0.1.1 · Lab reliability

- Isolate malformed or unreadable notes. Reject duplicate YAML properties.
- Report anonymous skip counts and fail empty health checks.
- Verify hard-linked wheel samples against their installed SHA-256 records.
- Support Windows setup without running a PowerShell script and preserve UTF-8 CLI output.
- Extend privacy, search, briefing, link, CLI and MCP regression tests.

The lab still reads fictional data only. It has no connection to a personal vault.

## 0.1.0 · Lab preview

Added 16 workflow guides covering 53 capabilities, a shared Python package, the lab CLI, seven read-only MCP tools, synthetic notes and automated tests.
