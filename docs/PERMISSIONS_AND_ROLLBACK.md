# macOS / Windows 权限弹窗、备份与回滚详解

## 一、macOS 权限放行清单

1. **管理员密码授权（`sudo`）**
   - 场景：启用 TUN、配置 IPv6 仅本地链路 `sudo networksetup -setv6linklocal "Wi-Fi"`。
   - 操作：输入开机密码直接回车（输入时不会显示 `*`）。
2. **Gatekeeper 隔离属性（`xattr`）**
   - 场景：通过国内镜像下载 `.dmg` 后首次打开提示“无法验证开发者”或“已损坏”。
   - 操作：核对文件来源无误后执行：
     ```bash
     xattr -dr com.apple.quarantine "/Applications/Clash Verge.app"
     ```
     或在 **系统设置 → 隐私与安全性** 点击 **仍要打开**。
3. **系统扩展与网络过滤（LuLu / Clash TUN）**
   - 场景：第一次开启 LuLu 出站防火墙或 Clash Verge 服务模式。
   - 操作：点击弹窗中的 **打开系统设置**，在 **隐私与安全性 → 网络扩展/后台项目** 启用允许，并在 VPN 配置弹窗点击 **允许**。
4. **登录项与 LaunchAgent 后台守护**
   - 场景：运行 `bash scripts/install-macos.sh` 注册 `~/Library/LaunchAgents/com.ai-ip-guard.watchdog.plist` 后。
   - 操作：保持 **系统设置 → 通用 → 登录项** 允许后台运行。验证命令：
     ```bash
     launchctl list | grep com.ai-ip-guard.watchdog
     ```

## 二、Windows 权限放行清单

1. **UAC 管理员提权**
   - 场景：添加 Windows Defender 防火墙出站拦截规则（`firewall\windows-firewall-lock.ps1`）或安装 TUN 服务。
   - 操作：右键 PowerShell → **以管理员身份运行**，或在 UAC 弹窗点 **是**。
2. **PowerShell 执行策略（ExecutionPolicy）**
   - 场景：提示“因为在此系统上禁止运行脚本”。
   - 操作：仅使用单次放行参数 `-ExecutionPolicy Bypass`，绝不永久降低系统安全策略：
     ```powershell
     powershell -ExecutionPolicy Bypass -File scripts\install-windows.ps1
     ```
3. **Windows Defender / SmartScreen 误报提示**
   - 场景：下载开源安装包或运行调用 `NtSuspendProcess` 的看门狗脚本触发启发式提示。
   - 操作：核对官方来源与 SHA256 后，在 SmartScreen 点击 **更多信息 → 仍要运行**；如脚本被误隔离，仅将 `%USERPROFILE%\.config\ai-ip-guard` 加入排除项。
4. **计划任务后台静默守护**
   - 场景：`scripts\install-windows.ps1` 注册 `AI-IP-Guard-Watchdog`。
   - 操作：默认通过 `pythonw.exe` 无黑框运行，可在 **任务计划程序** 查看状态。

## 三、备份、事务回滚与卸载还原

### 自动备份机制
每次通过 `ai-ip-guard-ctl.py configure` 写入文件前，都会在 `<state_dir>/backups/<YYYYMMDD_HHMMSS_ffffff>/` 保存：
- 所有原有文件的副本与 `sha256` 校验值
- `manifest.json`（含时间、原因、原有/新增标记）

**任何一步写入或后置校验失败，都会自动触发回滚，绝不会留下损坏配置或把你搞断网。**

### 手动回滚命令
```bash
# 查看备份历史
python3 scripts/ai-ip-guard-ctl.py backups

# 回滚到最新一次备份（可先加 --dry-run 预览）
python3 scripts/ai-ip-guard-ctl.py rollback --backup-id latest

# 回滚到指定备份 ID
python3 scripts/ai-ip-guard-ctl.py rollback --backup-id 20261227_180000_123456
```

### 防火墙规则一键移除
- macOS LuLu：打开 LuLu → Rules 删除对应拦截项，并恢复 IPv6 为自动 `sudo networksetup -setv6automatic "Wi-Fi"`。
- Windows 防火墙（管理员 PowerShell）：
  ```powershell
  powershell -ExecutionPolicy Bypass -File firewall\windows-firewall-unlock.ps1
  ```
