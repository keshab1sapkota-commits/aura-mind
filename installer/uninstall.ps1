[CmdletBinding(SupportsShouldProcess)]
param([Parameter(Mandatory)][string]$Lab)
$ErrorActionPreference = 'Stop'
if ($PSCmdlet.ShouldProcess($Lab, 'Uninstall Aura Mind into a recoverable archive')) {
    & uv run --no-project --python ">=3.11" python "$PSScriptRoot\lab.py" uninstall $Lab
    if ($LASTEXITCODE -ne 0) { throw 'Lab uninstall failed' }
}
