# macOS 与 Windows 系统权限弹窗逐项放行指南

可通过以下命令按当前系统实时生成简表：
```bash
python3 scripts/ai-ip-guard-ctl.py permissions
```

## macOS 常见弹窗与处理

| 弹窗 / 拦截现象 | 出现时机 | 正确处理方式 |
|-----------------|----------|--------------|
| **终端要求输入 Password (`sudo`)** | 开启 Clash TUN、配置 IPv6 仅本地链路、安装系统服务 | 直接输入 Mac 开机密码（**输入时屏幕不显示星号属正常**）并按回车 |
| **“无法验证开发者” / “已损坏” (Gatekeeper)** | 从国内镜像直接下载 `.dmg` 安装 Clash Verge Rev / LuLu | 执行 `xattr -dr com.apple.quarantine "/Applications/Clash Verge.app"`，或在 **系统设置 → 隐私与安全性** 点击 **仍要打开** |
| **系统扩展被阻止 / 添加 VPN 配置** | 首次启用 LuLu 防火墙或 Clash Verge TUN 模式 | 点 **打开系统设置**，在 **隐私与安全性** 允许网络扩展，并在 VPN 弹窗点 **允许** |
| **“已添加后台项目” (Login Items / LaunchAgent)** | 安装 `com.ai-ip-guard.watchdog.plist` 后 | 保持在 **系统设置 → 通用 → 登录项** 开启，确保重启后看门狗继续保护 |

## Windows 常见弹窗与处理

| 弹窗 / 拦截现象 | 出现时机 | 正确处理方式 |
|-----------------|----------|--------------|
| **UAC“你要允许此应用对你的设备进行更改吗？”** | 添加 Windows Defender 防火墙出站规则、启用 TUN 服务 | 核对程序为 PowerShell / Clash Verge Rev 后点 **是** |
| **“因为在此系统上禁止运行脚本” (ExecutionPolicy)** | 直接运行 `.ps1` 安装或防火墙脚本 | 使用单次放行参数：`powershell -ExecutionPolicy Bypass -File scripts\install-windows.ps1`（不永久降低系统安全策略） |
| **SmartScreen“Windows 已保护你的电脑” / Defender 误报** | 安装开源代理安装包，或看门狗调用 `NtSuspendProcess` 被启发式误报 | 先核对来源与 SHA256，SmartScreen 点 **更多信息 → 仍要运行**；如脚本被隔离可仅对 `%USERPROFILE%\.config\ai-ip-guard` 添加排除项 |
| **计划任务无黑框后台运行** | 注册 `AI-IP-Guard-Watchdog` 后 | 使用 `pythonw.exe` 静默守护，打开 **任务计划程序** 可查看状态 |
