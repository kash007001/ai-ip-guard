#Requires -Version 5.1
# Install ai-ip-guard skill into AI client skill directories on Windows.
# Safe: copies only skill files; never modifies proxy, firewall, or running apps.
param(
    [string]$Dest = ""
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
$SkillSrc = Join-Path $RepoRoot "skills\ai-ip-guard"

if (-not (Test-Path (Join-Path $SkillSrc "SKILL.md"))) {
    Write-Error "未找到 Skill 源码: $SkillSrc\SKILL.md"
    exit 1
}

if ($Dest) {
    $Targets = @($Dest)
} else {
    $Targets = @(
        (Join-Path $env:USERPROFILE ".claude\skills\ai-ip-guard"),
        (Join-Path $env:USERPROFILE ".gemini\config\skills\ai-ip-guard"),
        (Join-Path $env:USERPROFILE ".codex\skills\ai-ip-guard")
    )
}

$Installed = 0
foreach ($Target in $Targets) {
    $Parent = Split-Path -Parent $Target
    if ($Dest -or (Test-Path (Split-Path -Parent $Parent)) -or ($Target -like "*\.claude\*")) {
        New-Item -ItemType Directory -Force -Path $Parent | Out-Null
        if (Test-Path $Target) { Remove-Item -Recurse -Force $Target }
        Copy-Item -Recurse -Force $SkillSrc $Target
        Write-Host "[INSTALLED] $Target" -ForegroundColor Green
        $Installed++
    }
}

Write-Host "`n[OK] 已安装 $Installed 个客户端 Skill 目录！" -ForegroundColor Green
Write-Host "现在打开 Claude Code / Antigravity / Codex，输入: /ai-ip-guard 帮我配置好"
Write-Host "提示: 若在其他目录触发，可设置环境变量 AI_IP_GUARD_HOME=`"$RepoRoot`""
