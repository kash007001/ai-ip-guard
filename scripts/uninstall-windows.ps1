#Requires -Version 5.1
$ErrorActionPreference = "SilentlyContinue"

$InstallDir = Join-Path $env:USERPROFILE ".config\ai-ip-guard"
$InstallScript = Join-Path $InstallDir "ai_ip_guard.py"
$TaskName = "AI-IP-Guard-Watchdog"

Write-Host "[1/2] 停止并删除计划任务 $TaskName ..."
Stop-ScheduledTask -TaskName $TaskName
Unregister-ScheduledTask -TaskName $TaskName -Confirm:$false

Write-Host "[2/2] 解除只读属性并删除程序文件..."
if (Test-Path $InstallScript) {
    attrib -R $InstallScript
    Remove-Item -Force $InstallScript
}

Write-Host "[OK] 已卸载 AI IP Guard（配置文件 $InstallDir\config.json 已保留）。" -ForegroundColor Green
