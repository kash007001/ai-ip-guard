#Requires -Version 5.1
#Requires -RunAsAdministrator
<#
.SYNOPSIS
  一键移除所有由 AI IP Guard 创建的 Windows 防火墙规则。
#>

param(
    [string]$RulePrefix = "AI-IP-Guard-BlockDirect"
)

$rules = Get-NetFirewallRule -DisplayName "${RulePrefix}*" -ErrorAction SilentlyContinue
if ($rules) {
    $rules | Remove-NetFirewallRule
    Write-Host "[OK] 已移除 $($rules.Count) 条 AI IP Guard 防火墙规则。" -ForegroundColor Yellow
} else {
    Write-Host "[INFO] 未找到以 $RulePrefix 开头的防火墙规则。"
}
