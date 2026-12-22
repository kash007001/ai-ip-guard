#Requires -Version 5.1
$ErrorActionPreference = "Stop"

# 给核心程序与配置文件加上只读 + 拒绝当前用户写入权限，防止 AI 助手误改
$InstallDir = Join-Path $env:USERPROFILE ".config\ai-ip-guard"
$Files = @(
    (Join-Path $InstallDir "ai_ip_guard.py"),
    (Join-Path $InstallDir "config.json")
)

foreach ($f in $Files) {
    if (Test-Path $f) {
        attrib +R $f
        icacls $f /deny "${env:USERNAME}:(W,D)" | Out-Null
        Write-Host "[LOCKED] $f" -ForegroundColor Green
    }
}

Write-Host "`n[OK] 防篡改锁已开启！以后如需修改配置，请先运行: powershell -ExecutionPolicy Bypass -File scripts\unlock-windows.ps1"
