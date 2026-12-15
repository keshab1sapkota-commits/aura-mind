$Root = Split-Path -Parent $PSScriptRoot
Write-Output 'Preview only. No global installation or host registration was made by install.ps1.'
Write-Output (Join-Path $Root '.venv')
Write-Output 'Check manual host registrations separately. Nothing has been removed.'
