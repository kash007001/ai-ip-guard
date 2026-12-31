<#
.SYNOPSIS
  AI IP Guard — Windows 公共 Wi-Fi（星巴克 / 机场 / 酒店）直连登录与自动恢复助手
.DESCRIPTION
  在不破坏 Claude / AI-Guard 防泄露规则的前提下，临时关闭 Clash TUN（通过本地 API）与 Windows 系统代理，
  刷新 DNS 并使用系统默认浏览器打开认证页（优先抓 302 跳转，否则打开 http://neverssl.com）；
  登录完成后按回车自动恢复 Clash TUN 与系统代理。
.EXAMPLE
  powershell -ExecutionPolicy Bypass -File scripts\public-wifi-login-windows.ps1
#>

param(
    [string]$ClashApi = "http://127.0.0.1:9097",
    [string]$ClashSecret = ""
)

$ErrorActionPreference = "SilentlyContinue"
$RegPath = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings"

function Get-ClashHeaders {
    $h = @{ "Content-Type" = "application/json" }
    if ($ClashSecret) { $h["Authorization"] = "Bearer $ClashSecret" }
    return $h
}

function Get-TunEnabled {
    try {
        $resp = Invoke-RestMethod -Uri "$ClashApi/configs" -Headers (Get-ClashHeaders) -TimeoutSec 2
        return [bool]$resp.tun.enable
    } catch {
        return $false
    }
}

function Set-TunEnabled([bool]$Enabled) {
    try {
        $body = (@{ tun = @{ enable = $Enabled } } | ConvertTo-Json -Compress)
        Invoke-RestMethod -Method Patch -Uri "$ClashApi/configs" -Headers (Get-ClashHeaders) -Body $body -TimeoutSec 3 | Out-Null
    } catch {}
}

$PrevProxyEnable = (Get-ItemProperty -Path $RegPath -Name ProxyEnable -ErrorAction SilentlyContinue).ProxyEnable
$PrevTun = Get-TunEnabled

Write-Host "==========================================" -ForegroundColor Cyan
Write-Host "  Windows 公共 Wi-Fi 直连登录（AI IP Guard）" -ForegroundColor Cyan
Write-Host "==========================================" -ForegroundColor Cyan

try {
    Write-Host "🔓 正在临时关闭 Clash TUN 与 Windows 系统代理..."
    if ($PrevTun) { Set-TunEnabled $false }
    Set-ItemProperty -Path $RegPath -Name ProxyEnable -Value 0 | Out-Null
    ipconfig /flushdns | Out-Null

    # 探测 Windows / Apple 常见强制门户 302 跳转地址
    $TargetUrl = "http://neverssl.com"
    foreach ($probe in @("http://www.msftconnecttest.com/redirect", "http://captive.apple.com/hotspot-detect.html", "http://neverssl.com/")) {
        try {
            $req = [System.Net.HttpWebRequest]::Create($probe)
            $req.AllowAutoRedirect = $false
            $req.Timeout = 4000
            $req.Proxy = $null
            $res = $req.GetResponse()
            $loc = $res.Headers["Location"]
            $res.Close()
            if ($loc -and $loc -match "^https?://") {
                $TargetUrl = $loc
                Write-Host "🔗 已抓到认证跳转地址: $TargetUrl" -ForegroundColor Green
                break
            }
        } catch {}
    }

    Write-Host "🌐 正在打开浏览器完成 Wi-Fi 登录: $TargetUrl"
    Start-Process $TargetUrl

    Write-Host ""
    Write-Host "==========================================" -ForegroundColor Yellow
    Write-Host "  请在浏览器完成公共 Wi-Fi 登录！" -ForegroundColor Yellow
    Write-Host "  登录成功后再回到这里按【回车】恢复防护：" -ForegroundColor Yellow
    Write-Host "==========================================" -ForegroundColor Yellow
    [void](Read-Host)
}
finally {
    Write-Host ""
    Write-Host "🔄 正在自动恢复 Clash TUN 与 Windows 系统代理..."
    ipconfig /flushdns | Out-Null
    if ($PrevTun) { Set-TunEnabled $true }
    if ($null -ne $PrevProxyEnable) {
        Set-ItemProperty -Path $RegPath -Name ProxyEnable -Value $PrevProxyEnable | Out-Null
    }
    Write-Host "✅ 已全部恢复完成！" -ForegroundColor Green
}
