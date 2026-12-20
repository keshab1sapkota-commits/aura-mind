# Architecture

The agent reads a SKILL.md workflow when triggered. CLI and MCP call the same Python operations. Only the lab reader opens note contents. Search returns candidate passages with line numbers. The agent checks whether those passages support an answer.

```mermaid
flowchart TD
    Agent --> Skills
    Skills --> CLI
    Skills --> MCP
    CLI --> Engines
    MCP --> Engines
    Engines --> Reader[Allowlisted lab reader]
    Reader --> Lab[Invented Markdown]
```

The default is the embedded sample. An explicitly selected [synthetic workspace](workspaces.md) uses a separate read-only profile. Allowlisted directories, restricted names, link checks and explicit approved metadata reduce accidental exposure. This prototype assumes a trusted installation directory. Agents with other filesystem tools retain their own access.

Safety helpers compare fingerprints and classify potential restores in memory. Transactions, persistent approvals, rollback, locking, real-vault indexing and automation need separate implementations and acceptance tests. No operation registered by this release can commit changes.
