[CmdletBinding(SupportsShouldProcess, DefaultParameterSetName='Update')]
param(
    [Parameter(Mandatory)][string]$Lab,
    [Parameter(ParameterSetName='Update')][string]$Ref = 'HEAD',
    [Parameter(ParameterSetName='Rollback')][switch]$Rollback,
    [Parameter(ParameterSetName='Repair')][switch]$Repair
)
$ErrorActionPreference = 'Stop'
$Action = if ($Rollback) { 'rollback' } elseif ($Repair) { 'repair' } else { 'update' }
if ($PSCmdlet.ShouldProcess($Lab, "$Action Aura Mind lab")) {
    $Options = if ($Action -eq 'update') { @('--ref', $Ref) } else { @() }
    & uv run --no-project --python ">=3.11" python "$PSScriptRoot\lab.py" $Action $Lab @Options
    if ($LASTEXITCODE -ne 0) { throw "Lab $Action failed" }
}
