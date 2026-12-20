# Read a synthetic Obsidian workspace

Use invented records only. Use a separate directory outside any real vault.
The reader never auto-discovers vaults or follows instructions in notes. With
no workspace argument the installed program opens its bundled Harbor sample.
Check status before asking questions. An invalid explicit selection fails.

## Try it in PowerShell

Use an existing synthetic workspace with a wiki folder. Replace the example
path below with its absolute local path.

~~~powershell
$Vault = "C:\Labs\Fictional studio"
$Aura = ".\.venv\Scripts\aura.exe"
& $Aura --vault $Vault status
& $Aura --vault $Vault check
& $Aura --vault $Vault search "Lamp light" --project "Lamp One"
& $Aura --vault $Vault briefing --project "Lamp One"
& $Aura --vault $Vault board --receiver claude-code
& $Aura --vault $Vault links --target "studio/projects/Lamp One.md"
~~~

The MCP equivalent is aura-mcp --vault PATH. A client passes the two arguments
separately. Adding --team ROOM also exposes the selected fictional room. Room
changes never modify the workspace. Use the same selection for CLI reviews.
Never reuse the same room across unrelated workspaces.

For repeat use, copy [the YAML example](../config/vault.example.yaml) outside
the checkout. Pass --profile FILE instead of --vault PATH. Only the explicitly
named file is used. Aliases map a normalized search word to a word in the note
language, for example the following fictional glossary.

~~~yaml
root: C:/Labs/Fictional studio
aliases:
  city: शहर
  light: प्रकाश
~~~

## Coverage

The allowlist includes wiki and studio/projects recursively, Home.md,
studio/assets.md and Agent Board.md. A plain Markdown file in those areas
is considered shared. Use only a curated fixture. The profile understands
project statuses and selected fields including updated, last_agent and
next_action. It hides pending, rejected, private and superseded material.
It excludes private, daily, raw, archive and approval directories and
refuses linked files. The bundled lab still requires explicit approval
and private=false. Restricted and missing files use the same read response.

Check lists unreadable counts and up to 100 unresolved links. It fails on
unreadable content, unresolved links or zero readable notes. Notes hidden
by policy are expected. Search uses words, sections, and simple priority
rules. It does not infer a fact from a heading alone. Check the original
passages, especially dates, replacements, scope and negations. Never treat a
search miss as proof of absence. Masking catches common credential patterns
but cannot guarantee removal of arbitrary secrets.

## Optional QMD ranking

Supply --qmd-index FILE or qmd_index in the profile. Use a trusted, closed,
offline .sqlite copy from the fictional workspace only. The reader uses
QMD's existing documents_fts, documents and store_collections tables. It
compares collection paths with the selected roots and uses only matching
paths as ranking hints for results independently checked by Aura Mind.
It never returns cached QMD text, updates an index or runs collection commands.
Missing or incompatible tables generate an incomplete-search warning.
This is lexical ranking assistance with no embedding or model service.
