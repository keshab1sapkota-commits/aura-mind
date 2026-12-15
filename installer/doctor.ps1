$ErrorActionPreference = 'Stop'
$Aura = Join-Path (Split-Path -Parent $PSScriptRoot) '.venv\Scripts\aura.exe'
if (-not (Test-Path -LiteralPath $Aura)) { throw 'Run installer\install.ps1 first.' }
foreach ($Command in 'status','check','test') {
    & $Aura $Command
    if ($LASTEXITCODE -ne 0) { throw "Failed check $Command" }
}
