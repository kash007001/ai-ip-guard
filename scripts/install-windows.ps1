#Requires -Version 5.1
$ErrorActionPreference = "Stop"

$RepoRoot = Split-Path -Parent $PSScriptRoot
$InstallDir = Join-Path $env:USERPROFILE ".config\ai-ip-guard"
$InstallScript = Join-Path $InstallDir "ai_ip_guard.py"
$ConfigFile = Join-Path $InstallDir "config.json"
$TaskName = "AI-IP-Guard-Watchdog"

$PythonCmd = Get-Command pythonw.exe -ErrorAction SilentlyContinue
if (-not $PythonCmd) {
    $PythonCmd = Get-Command python.exe -ErrorAction SilentlyContinue
}
if (-not $PythonCmd) {
    Write-Error "未找到 Python 3，请先从 https://www.python.org/downloads/ 安装 Python 3（安装时勾选 Add Python to PATH）。"
    exit 1
}

New-Item -ItemType Directory -Force -Path $InstallDir | Out-Null

if (-not (Test-Path $ConfigFile)) {
    Write-Host "[!] 未检测到配置文件，正在启动交互式配置向导..." -ForegroundColor Yellow
    & python.exe (Join-Path $RepoRoot "scripts\setup_wizard.py")
}

Write-Host "[1/2] 复制核心程序到 $InstallScript ..."
Copy-Item -Force (Join-Path $RepoRoot "ai_ip_guard.py") $InstallScript

Write-Host "[2/2] 注册 Windows 后台静默开机自启任务 ($TaskName) ..."
$Action = New-ScheduledTaskAction -Execute $PythonCmd.Source -Argument "`"$InstallScript`" -c `"$ConfigFile`""
$Trigger = New-ScheduledTaskTrigger -AtLogOn
$Settings = New-ScheduledTaskSettingsSet `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -ExecutionTimeLimit ([TimeSpan]::Zero) `
    -RestartCount 999 `
    -RestartInterval (New-TimeSpan -Minutes 1)

Register-ScheduledTask `
    -TaskName $TaskName `
    -Action $Action `
    -Trigger $Trigger `
    -Settings $Settings `
    -Description "AI IP Guard background watchdog (freeze on timeout, kill on IP leak)" `
    -Force | Out-Null

Start-ScheduledTask -TaskName $TaskName

Write-Host ""
Write-Host "[OK] 安装完成！AI IP Guard 已在后台静默运行（无黑框）。" -ForegroundColor Green
Write-Host "  查看日志: Get-Content `"$InstallDir\ai-ip-guard.log`" -Tail 30 -Wait"
Write-Host "  开启防篡改锁: powershell -ExecutionPolicy Bypass -File scripts\lock-windows.ps1"
Write-Host "  卸载服务命令: powershell -ExecutionPolicy Bypass -File scripts\uninstall-windows.ps1"
