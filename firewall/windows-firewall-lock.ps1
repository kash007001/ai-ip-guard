#Requires -Version 5.1
#Requires -RunAsAdministrator
<#
.SYNOPSIS
  AI IP Guard — Windows Defender 防火墙出站拦截脚本
  阻止指定 AI 程序直接访问公网（仅允许访问本机代理 127.0.0.1），
  即使代理软件未启动或守护脚本停止，也无法直连暴露真实 IP。

.EXAMPLE
  powershell -ExecutionPolicy Bypass -File firewall\windows-firewall-lock.ps1 -ProgramPath "$env:LOCALAPPDATA\AnthropicClaude\claude.exe"
#>

param(
    [Parameter(Mandatory = $true)]
    [string]$ProgramPath,

    [string]$RulePrefix = "AI-IP-Guard-BlockDirect"
)

$ErrorActionPreference = "Stop"

if (-not (Test-Path $ProgramPath)) {
    Write-Error "未找到程序文件: $ProgramPath"
    exit 1
}

$FullPath = (Resolve-Path $ProgramPath).Path
$RuleName = "${RulePrefix}-$(Split-Path -Leaf $FullPath)"

# 清理同名旧规则
Get-NetFirewallRule -DisplayName $RuleName -ErrorAction SilentlyContinue | Remove-NetFirewallRule

# 阻止该程序向所有非回环公网地址发起出站连接（保留 127.0.0.1 / ::1 供本地代理使用）
# 注意：Windows 防火墙中 Block 规则优先级高于 Allow，因此直接指定非回环远端地址段进行拦截
$PublicRanges = @(
    "0.0.0.0-126.255.255.255",
    "128.0.0.0-255.255.255.255"
)

New-NetFirewallRule `
    -DisplayName $RuleName `
    -Direction Outbound `
    -Program $FullPath `
    -RemoteAddress $PublicRanges `
    -Action Block `
    -Profile Any `
    -Description "Blocked by AI IP Guard: prevents direct internet egress (local proxy 127.0.0.1 still allowed)." | Out-Null

# 同时拦截该程序直接走 IPv6 出站（防止 IPv6 泄露）
New-NetFirewallRule `
    -DisplayName "${RuleName}-IPv6" `
    -Direction Outbound `
    -Program $FullPath `
    -RemoteAddress "::/1","8000::/1" `
    -Action Block `
    -Profile Any `
    -Description "Blocked by AI IP Guard: prevents direct IPv6 egress." | Out-Null

Write-Host "[OK] 已添加 Windows 防火墙出站保护规则：$RuleName" -ForegroundColor Green
Write-Host "     程序仅能通过本地代理 (127.0.0.1) 通信，无法直连公网或通过 IPv6 泄露。"
Write-Host "     如需解除，请以管理员身份运行: powershell -ExecutionPolicy Bypass -File firewall\windows-firewall-unlock.ps1"
