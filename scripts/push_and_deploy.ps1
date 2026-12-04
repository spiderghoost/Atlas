<#
.SYNOPSIS
    One-command commit -> GitHub push -> live Azure VM deploy from Windows VS Code!
.EXAMPLE
    .\scripts\push_and_deploy.ps1 -Message "Update home banner" -VmHost "20.123.45.67"
#>
param(
    [string]$Message = "Update ATLAS",
    [string]$VmHost = $env:ATLAS_AZURE_HOST,
    [string]$VmUser = "azureuser",
    [string]$KeyPath = "C:\Users\hp\.ssh\atlas-vm_key.pem"
)

$ErrorActionPreference = "Stop"
Set-Location "D:\graduation\Atlas"

Write-Host "[1/3] Staging & committing local changes..." -ForegroundColor Cyan
git add -A
$staged = git diff --cached --name-only
if ($staged) {
    git commit -m $Message
} else {
    Write-Host "No new file changes to commit — proceeding with push & deploy." -ForegroundColor Yellow
}

Write-Host "[2/3] Pushing main to GitHub (spiderghoost/Atlas)..." -ForegroundColor Cyan
git push origin main

if (-not $VmHost) {
    $cfgFile = Join-Path $PSScriptRoot "..\.azure_vm_host"
    if (Test-Path $cfgFile) { $VmHost = (Get-Content $cfgFile -Raw).Trim() }
}
if (-not $VmHost) {
    Write-Host "[WARN] Set -VmHost <IP_or_domain> or save IP in .azure_vm_host to auto-deploy via SSH." -ForegroundColor Yellow
    exit 0
}

Write-Host "[3/3] Updating live Azure VM ($VmUser@$VmHost)..." -ForegroundColor Cyan
ssh -i $KeyPath -o StrictHostKeyChecking=accept-new "$VmUser@$VmHost" "bash /home/azureuser/Atlas/scripts/update_atlas.sh"
Write-Host "[OK] Live site updated cleanly!" -ForegroundColor Green
