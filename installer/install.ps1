[CmdletBinding(SupportsShouldProcess)]
param([string]$Lab, [string]$Ref = "HEAD")
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
if ($Lab) {
    if ($PSCmdlet.ShouldProcess($Lab, "Install the three Aura Mind lab clients")) {
        & uv run --no-project --python ">=3.11" python "$PSScriptRoot\lab.py" install $Lab --ref $Ref
        if ($LASTEXITCODE -ne 0) { throw "Lab installation failed" }
    }
    return
}
if (-not $PSCmdlet.ShouldProcess($Root, 'Install locked lab dependencies into .venv')) { return }
Push-Location -LiteralPath $Root
try {
    if ($env:UV_PROJECT_ENVIRONMENT) { throw 'Clear UV_PROJECT_ENVIRONMENT before installing.' }
    uv sync --locked --inexact --link-mode copy
    if ($LASTEXITCODE -ne 0) { throw 'Installation failed' }
    & "$PSScriptRoot\doctor.ps1"
} finally { Pop-Location }
