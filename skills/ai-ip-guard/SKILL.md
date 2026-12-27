---
name: ai-ip-guard
description: >-
  Cross-platform AI account anti-leak & risk-control automation skill for macOS and Windows.
  Triggered by `/ai-ip-guard` or requests like "帮我配置好防风控/防真实IP泄露环境".
  Automatically detects OS/proxy/firewall/port conflicts, selects Mainland China download mirrors,
  parses existing VPN subscriptions (filtering CN/HK/MO/RU/BY high-risk nodes) with auto or manual
  exit node selection, generates multi-client anti-leak rules (Claude/Cursor/Chrome/Firefox,
  WebRTC/STUN/QUIC/DNS/IPv6), handles OS permission guidance, performs timestamped backups with
  auto-rollback, and runs closed-loop doctor verification without exposing secrets.
---

# AI IP Guard (`/ai-ip-guard`)

当用户调用 `/ai-ip-guard`（例如说“帮我配置好”）时，按以下 6 步端到端安全编排。**全程严禁打印或上传用户订阅链接、节点密码、UUID、机场 token；修改任何配置前必须先创建时间戳备份；不得擅自重启用户正在运行且未获授权修改的代理进程。**

## 快速定位命令入口

优先使用仓库内的 `scripts/ai-ip-guard-ctl.py`（若用户仅单独安装了本 Skill 目录，可运行 `scripts/run_guard.py`）：

- macOS / Linux：`python3 scripts/ai-ip-guard-ctl.py <subcommand>`
- Windows PowerShell：`python scripts\ai-ip-guard-ctl.py <subcommand>`

## 标准 6 步全自动编排流程

### 第 1 步：只读环境与冲突检测 + 权限清单
```bash
python3 scripts/ai-ip-guard-ctl.py detect
python3 scripts/ai-ip-guard-ctl.py permissions
```
向用户简短汇报：
- 操作系统 / Python / 包管理器状态
- 已安装的代理客户端与防火墙（Clash Verge Rev / Mihomo / Sing-box / Surge / LuLu / Windows Defender）
- 端口占用（7890 / 7897 / 9090 / 9097 等）、多代理并存冲突、系统代理与 TUN 并存提醒
- 即将遇到的系统权限弹窗（见 [`references/permissions-macos-windows.md`](./references/permissions-macos-windows.md)）

### 第 2 步：中国大陆镜像测速与安装清单确认（仅在缺依赖时）
```bash
python3 scripts/ai-ip-guard-ctl.py mirrors
python3 scripts/ai-ip-guard-ctl.py install-plan
```
- **不要静默安装软件！** 先把必备/推荐软件、国内加速下载地址（GHFast / GHProxy / 清华 Homebrew 源 / 官方直连回退）及系统权限提示列给用户确认。
- 用户确认后再引导或执行对应的包管理器命令 / 下载链接（注意核对 SHA256 与 Gatekeeper `xattr` / SmartScreen 提示）。

### 第 3 步：解析已有 VPN 订阅 + 过滤高危节点 + 选定出口线路
询问用户是否允许自动扫描本机代理配置目录，或提供本地订阅文件路径：
```bash
# 方式 A：扫描本机代理配置目录（脱敏输出）
python3 scripts/ai-ip-guard-ctl.py scan-subs --probe

# 方式 B：指定本地订阅文件
python3 scripts/ai-ip-guard-ctl.py scan-subs --file "/path/to/profile.yaml" --no-system-scan --probe
```
- 自动剔除信息提示节点与高危地区（`CN / HK / MO / RU / BY / IR / KP / SY / CU`）。
- 优先按安全地区（`KR / JP / US / SG` 一线，其他可用安全地区二线）+ 纯净特征 + 连通性/延迟排序。
- 向用户展示脱敏后的推荐节点和前排候选列表：**支持用户说“自动选优”，也支持手动指定最终节点名称或编号**。
- **隐私红线**：绝不要让用户把包含 token 的订阅链接或节点密码直接粘贴进聊天；如需 URL 读取，仅在本地终端命令中安全传参。

### 第 4 步：Dry-Run 演练 → 正式应用（自动时间戳备份 + 失败自动回滚）
先跑演练给用户确认将写入的规则范围：
```bash
python3 scripts/ai-ip-guard-ctl.py configure \
  --file "/path/to/profile.yaml" --no-system-scan \
  --node "<用户选定的节点名>" \
  --clients claude,cursor,chrome,firefox \
  --dry-run
```
用户确认后去掉 `--dry-run` 正式执行（自动创建 `~/.config/ai-ip-guard/backups/<timestamp>/`，任一写入或校验失败自动回滚，绝不把用户搞断网）：
- 生成 `config.json`（看门狗：超时先冻结 → 恢复解冻 → 连续 3 次超时/真断线 0 秒熔断）
- 生成 `clash-override.js` & `clash-rules-fragment.yaml`（`AI-Guard` 策略组绝无 `DIRECT`、禁 QUIC UDP/443、禁 WebRTC/STUN、防 DNS 泄露 `fake-ip` + DoH、禁 IPv6、覆盖 OAuth/Stripe/Persona KYC/Cloudflare 验证域名）
- 生成 `firefox-ai-user.js` 与 `chromium-flags.txt`（独立隔离配置锁定代理并禁 WebRTC/QUIC/DoH 旁路）

### 第 5 步：闭环自检（Doctor）
```bash
python3 scripts/ai-ip-guard-ctl.py doctor
```
输出并解释每一项状态（`PASS / WARN / FAIL / SKIP`）：
- 配置文件有效性
- 代理实时连通性 & 出口国家 IP-echo 一致性
- DNS 防泄露 / IPv6 关闭 / WebRTC 与 QUIC 阻断规则
- 看门狗“冻结 → 确认 → 熔断”状态机内存自检
- 备份就绪状态

### 第 6 步：收尾指引（守护进程 / 防火墙 / 防篡改锁 / 一键回滚）
- 注册开机静默守护（需用户确认）：
  - macOS：`bash scripts/install-macos.sh`（可选 `bash scripts/lock-macos.sh`）
  - Windows：`powershell -ExecutionPolicy Bypass -File scripts\install-windows.ps1`（可选 `lock-windows.ps1`）
- 出站防火墙底层兜底：
  - macOS：参考 `firewall/MACOS_LULU_GUIDE.md` 配置 LuLu
  - Windows：`powershell -ExecutionPolicy Bypass -File firewall\windows-firewall-lock.ps1 -ProgramPath "<AI程序路径>"`
- **一键回滚命令**：
  ```bash
  python3 scripts/ai-ip-guard-ctl.py rollback --backup-id latest
  ```

## 多端专属适配参考
- 多端安装命令（Claude Code / Antigravity / Cursor / Codex）：[`references/install-clients.md`](./references/install-clients.md)
- DeepSeek 客户端适配：[`references/deepseek-system-prompt.md`](./references/deepseek-system-prompt.md)
- 豆包客户端（工作模式 / Work Mode）适配：[`references/doubao-work-mode.md`](./references/doubao-work-mode.md)
- macOS / Windows 权限弹窗逐项放行指南：[`references/permissions-macos-windows.md`](./references/permissions-macos-windows.md)
