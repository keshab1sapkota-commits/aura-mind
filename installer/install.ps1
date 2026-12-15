[CmdletBinding(SupportsShouldProcess)]
param()
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
if (-not $PSCmdlet.ShouldProcess($Root, 'Install locked lab dependencies into .venv')) { return }
Push-Location -LiteralPath $Root
try {
    if ($env:UV_PROJECT_ENVIRONMENT) { throw 'Clear UV_PROJECT_ENVIRONMENT before installing.' }
    uv sync --locked --inexact --link-mode copy
    if ($LASTEXITCODE -ne 0) { throw 'Installation failed' }
    & "$PSScriptRoot\doctor.ps1"
} finally { Pop-Location }
