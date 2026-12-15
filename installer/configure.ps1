param([ValidateSet("codex","claude-code","antigravity","generic")][string]$Agent = 'generic')
$Root = Split-Path -Parent $PSScriptRoot
$Exe = Join-Path $Root '.venv\Scripts\aura-mcp.exe'
if (-not (Test-Path -LiteralPath $Exe)) { throw 'Install the lab first.' }
$Example = Get-Content -LiteralPath (Join-Path $Root "adapters\$Agent\mcp.example") -Raw
$Example.Replace('REPLACE_WITH_EXE', $Exe.Replace('\','/'))
