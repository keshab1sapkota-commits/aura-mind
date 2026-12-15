$Root = Split-Path -Parent $PSScriptRoot
git -C $Root status --short --branch
Write-Output 'Preview only. Review upstream changes before manually updating the checkout and rerunning install.ps1.'
