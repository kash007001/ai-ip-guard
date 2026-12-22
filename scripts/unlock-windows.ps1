#Requires -Version 5.1
$ErrorActionPreference = "SilentlyContinue"

$InstallDir = Join-Path $env:USERPROFILE ".config\ai-ip-guard"
$Files = @(
    (Join-Path $InstallDir "ai_ip_guard.py"),
    (Join-Path $InstallDir "config.json")
)

foreach ($f in $Files) {
    if (Test-Path $f) {
        icacls $f /remove:d $env:USERNAME | Out-Null
        attrib -R $f
        Write-Host "[UNLOCKED] $f" -ForegroundColor Yellow
    }
}

Write-Host "[OK] 防篡改锁已解除。"
