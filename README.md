# AI IP Guard

> **跨平台 AI 账号防真实 IP 泄露保护套（macOS / Windows / iOS / Android）**
>
> 不限代理软件 · 零第三方依赖 · 电脑卡顿不误杀 · 真正断线 0 秒熔断 · 防 AI 自行篡改

[![Tests](https://github.com/kash007001/ai-ip-guard/actions/workflows/test.yml/badge.svg)](https://github.com/kash007001/ai-ip-guard/actions/workflows/test.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](./LICENSE)
[![Python 3.8+](https://img.shields.io/badge/Python-3.8%2B-blue.svg)](https://www.python.org/)

---

## 为什么需要 AI IP Guard？

很多 AI 服务（如 Claude 等）对 IP 地区非常敏感，只要代理闪退、模式切错、或者切到直连哪怕 **1 秒钟**，账号就可能被封。

传统“简单粗暴”的保护脚本有两大痛点：
1. **电脑一卡就误杀**：渲染视频、跑代码时 CPU 满载，代理检查超时 1 秒，脚本就把你正在聊天的窗口直接杀掉，上下文全丢。
2. **绑死单一软件**：只能配合某个特定代理软件或某一条固定线路使用，换电脑、换代理、换手机就没法用。

**AI IP Guard 用“先冻住、再确认、真漏即杀”彻底解决这两个问题：**

```mermaid
flowchart LR
    A["定时巡检代理状态 (每 0.25 秒)"] --> B{"检查结果?"}
    B -->|"正常"| C["如果之前被冻住 -> 立刻解冻恢复"]
    B -->|"只是超时 (电脑卡顿)"| D{"连续超时 < 3 次?"}
    D -->|"是 (第 1~2 次)"| E["立刻冻结进程 (SIGSTOP / Suspend)<br/>0 流量发出 · 窗口不闪退"]
    D -->|"否 (第 3 次)"| F["强制关闭进程 (Kill)"]
    B -->|"明确异常 (断网/关TUN/变DIRECT/切错国家)"| F
```

- **电脑卡顿时**：第 1、2 次超时会**立刻把目标进程“冻住”**（macOS 用 `SIGSTOP`，Windows 用 `NtSuspendProcess`）。被冻住期间**一个数据包也发不出去**，等 1 秒后电脑不卡了自动解冻，**窗口不会闪退、聊天不会丢**！
- **代理真出事时**：一旦检测到代理退出、TUN 关闭、节点变成 `DIRECT`/`REJECT`、或出口国家漂移，**毫秒级直接强杀**，绝不留任何泄露窗口。
- **不限代理软件、不限线路**：支持用户自定义任何国家/地区线路，内置 4 种通用检测器（可单选也可组合）：
  1. **Clash 系 API**（Clash Verge Rev / Clash Party / FlClash / Mihomo / Stash）
  2. **通用本地代理端口**（v2rayN / V2Ray / Sing-box / Shadowsocks / Surge / Hiddify 等任意 HTTP/SOCKS5 代理）
  3. **纯 VPN / TUN 虚拟网卡**（WireGuard / Tailscale / OpenVPN / 系统 TUN）
  4. **出口国家定期校验**（可选，自定义允许/禁止的国家代码，防止节点悄悄漂移）

---

## ✨ 全新 v2：`/ai-ip-guard` 一句话全自动技能包

现在只要安装一次 Skill，调用 `/ai-ip-guard` 说一句 **“帮我配置好”**，即可全自动完成：**只读环境/冲突检测 → 中国大陆镜像源择优安装 → VPN 订阅解析与高危节点过滤（支持自动/手动选线）→ 多端锁线与 WebRTC/STUN/QUIC/DNS 防泄露规则 → 时间戳备份与失败自动回滚 → 闭环体检（Doctor）**。

![全自动防风控闭环流程](./docs/assets/architecture-flow.svg)

```bash
# 标准一行安装（兼容 Claude Code / Antigravity / Cursor / Codex）
npx skills add kash007001/ai-ip-guard
```

| 入口 / 教程 | 说明 |
|-------------|------|
| [**女生友好 · 零基础图文使用说明 (`docs/GIRLS_GUIDE.md`)**](./docs/GIRLS_GUIDE.md) | 4 张马卡龙系高清矢量图解 + 桌面隐私体检 + 旧封号残留安全清理 4 步清单 |
| [**零基础完整图文教程 (`docs/TUTORIAL.md`)**](./docs/TUTORIAL.md) | 全客户端/选线/权限/回滚手把手教程 |
| [**多端快速接入速查卡 (`docs/CLIENTS_SETUP.md`)**](./docs/CLIENTS_SETUP.md) | Claude Code / Antigravity / Cursor / Codex / DeepSeek / 豆包工作模式 |
| [**DeepSeek 客户端专属适配 (`adapters/deepseek/`)**](./adapters/deepseek/README.md) | 复制即用系统指令 + 逐步命令引导（严禁贴出订阅链接与密码） |
| [**公共 Wi-Fi 认证兼容指南 (`docs/PUBLIC_WIFI_CAPTIVE_PORTAL.md`)**](./docs/PUBLIC_WIFI_CAPTIVE_PORTAL.md) | 星巴克 / 机场 / 酒店强制门户排查、Proxy Guard 压制、LuLu 审计与僵尸路由清理 |
| [**豆包客户端工作模式适配 (`adapters/doubao/`)**](./adapters/doubao/README.md) | 专为豆包 Work Mode 定制的分阶段确认工作流模板 |
| [**权限弹窗、备份与一键回滚 (`docs/PERMISSIONS_AND_ROLLBACK.md`)**](./docs/PERMISSIONS_AND_ROLLBACK.md) | macOS `sudo`/Gatekeeper `xattr`/LuLu/LaunchAgent & Windows UAC/ExecutionPolicy/Defender |

### CLI 自动化引擎速查（零第三方依赖）

```bash
python3 scripts/ai-ip-guard-ctl.py detect                       # 只读检测 OS/代理/防火墙/端口与并存冲突
python3 scripts/ai-ip-guard-ctl.py mirrors                      # 中国大陆加速镜像池测速择优（GHFast/GHProxy/清华源）
python3 scripts/ai-ip-guard-ctl.py install-plan                 # 生成待确认软件安装清单（国内源优先 + 官方回退）
python3 scripts/ai-ip-guard-ctl.py scan-subs --probe --interactive  # 订阅解析、过滤 CN/HK/MO/RU/BY、手动/自动选线
python3 scripts/ai-ip-guard-ctl.py configure --dry-run          # 先演练预览改动，去掉 --dry-run 自动备份并应用
python3 scripts/ai-ip-guard-ctl.py doctor                       # 闭环体检（出口IP/DNS/WebRTC/QUIC/桌面隐私/看门狗状态机自检）
python3 scripts/ai-ip-guard-ctl.py privacy-check                # 只读检查 Claude 桌面版版本与 umber-finch.bin 遗留检测模块
python3 scripts/ai-ip-guard-ctl.py cleanup                      # 旧封号残留缓存/登录态/隔离浏览器清理预览（加 --apply 执行隔离备份清理）
python3 scripts/ai-ip-guard-ctl.py rollback --backup-id latest  # 一键还原并清理新增文件
```

---

## 全平台 1 分钟快速上手（不懂代码也能用）

### 1. macOS 电脑端

打开「终端 (Terminal)」，复制粘贴以下 3 行命令：

```bash
git clone https://github.com/kash007001/ai-ip-guard.git
cd ai-ip-guard
bash scripts/install-macos.sh
```

脚本会自动弹出**中文交互式配置向导**（只需按提示输入 `1/2/3` 选择你的代理软件），测通后自动注册开机后台静默守护。

- 开启防篡改锁（防止 AI 工具误改脚本）：`bash scripts/lock-macos.sh`
- 以后想改配置先解锁：`bash scripts/unlock-macos.sh`
- 一键卸载：`bash scripts/uninstall-macos.sh`

---

### 2. Windows 电脑端

1. 确保电脑已安装 Python 3（安装时勾选 `Add Python to PATH`）。
2. 打开 PowerShell，运行：

```powershell
git clone https://github.com/kash007001/ai-ip-guard.git
cd ai-ip-guard
powershell -ExecutionPolicy Bypass -File scripts\install-windows.ps1
```

向导完成后会自动注册为 Windows 计划任务，通过 `pythonw.exe` **后台静默运行（无黑框）**，开机自启。

- 开启防篡改锁：`powershell -ExecutionPolicy Bypass -File scripts\lock-windows.ps1`
- 解锁配置：`powershell -ExecutionPolicy Bypass -File scripts\unlock-windows.ps1`
- 一键卸载：`powershell -ExecutionPolicy Bypass -File scripts\uninstall-windows.ps1`

---

### 3. 手机端（iOS & Android 全通用）

手机系统不允许后台脚本强杀 App，因此我们为手机端准备了 **“一键导入规则 + 断网熔断 + 禁 QUIC/IPv6 + 系统防漏开关”** 全套方案，覆盖所有主流软件：

| 平台 | 支持软件 | 直接使用的文件 |
|------|----------|----------------|
| **iOS** | 小火箭（Shadowrocket） | [`mobile/shadowrocket-ai-guard.module`](./mobile/shadowrocket-ai-guard.module) |
| **iOS / Android** | Clash / FlClash / Stash / Mihomo | [`mobile/clash-override.js`](./mobile/clash-override.js)（一键覆写）或 [`mobile/clash-mihomo-ai-guard.yaml`](./mobile/clash-mihomo-ai-guard.yaml) |
| **iOS** | Surge / Loon / Quantumult X | [`surge`](./mobile/surge-ai-guard.sgmodule) · [`loon`](./mobile/loon-ai-guard.plugin) · [`qx`](./mobile/quantumult-x-ai-guard.snippet) |
| **Android** | Sing-box / Nekobox / Hiddify / v2rayNG | [`mobile/sing-box-ai-guard.json`](./mobile/sing-box-ai-guard.json) + **安卓系统“始终开启 VPN + 阻止未使用 VPN 的连接”** |

👉 **完整傻瓜式图文步骤与 6 大防漏隐形坑检查表，请直接阅读：** [**`mobile/MOBILE_GUIDE.md`**](./mobile/MOBILE_GUIDE.md)

---

## 六层纵深防护体系（完整闭环）

本工具不只是“一个看门狗脚本”，而是把整套经过实战验证的防漏体系做成了**跨平台、不限代理、零代码门槛的六层保护**：

| 层级 | 模块位置 | 保护什么 |
|------|----------|----------|
| **1. 系统出站防火墙** | [`firewall/`](./firewall/) | **macOS LuLu 防火墙指南 + IPv6 封堵** / **Windows 自带防火墙一键脚本**，底层物理拦死 AI 软件直连公网 |
| **2. 启动前门禁** | [`launchers/safe_launch.py`](./launchers/safe_launch.py) | 启动前先跑健康检查 + 可选 `/cdn-cgi/trace` 校验出口国家/专属 IP，**不达标直接拒绝启动** |
| **3. 专用浏览器启动器** | [`launchers/safe_browser.py`](./launchers/safe_browser.py) | 独立隔离配置目录 + 强锁代理 + **强制禁用非代理 WebRTC UDP**，不影响日常浏览器 |
| **4. 后台双保险守护** | [`ai_ip_guard.py`](./ai_ip_guard.py) | 卡顿超时先**冻结进程**（0 流量、不闪退）、恢复自动解冻、真断线立刻强杀 + **自动 `DELETE /connections` 掐断残留长连接** |
| **5. 防 AI 篡改双层锁** | [`anti-tamper/`](./anti-tamper/) | AI 禁区规则（`settings.json`）+ 系统只读不可变锁（`chflags` / `icacls`），防 AI 自己关掉保护 |
| **6. 手机端通用熔断** | [`mobile/`](./mobile/) | iOS（小火箭 / Clash / Surge / Loon / QX）+ Android（Clash / Sing-box / v2rayNG + 系统级“阻止未使用 VPN 的连接”） |

---

## 进阶防护：防止 AI 编程助手自己改坏你的保护脚本

如果你平时用 Claude Code 等 AI 工具写代码、跑终端命令，强烈建议顺手启用 **双层防篡改**：
1. **AI 禁区规则**：参考 [`anti-tamper/claude-settings-deny.example.json`](./anti-tamper/claude-settings-deny.example.json)，禁止 AI 读写本工具和 `settings.json`。
2. **系统只读锁**：运行上面提供的 `lock-macos.sh` 或 `lock-windows.ps1`。

详见：[**`anti-tamper/README.md`**](./anti-tamper/README.md)

---

## 常用调试命令

```bash
# 单次体检（检查你的配置是否能连上代理，不会关闭任何程序）
python3 ai_ip_guard.py -c ~/.config/ai-ip-guard/config.json --check-once

# 演练模式（只打印日志，不实际冻结或关闭任何程序，方便放心测试）
python3 ai_ip_guard.py -c ~/.config/ai-ip-guard/config.json --dry-run -v
```

---

## 常见问题（FAQ）

**Q：电脑和手机开着代理，会不会让微信、抖音等本地软件绕一大圈变慢？**
A：**不会！** 电脑端和手机端都采用**精准分流（规则模式 `rule` / 配置模式 `Config`）**，微信、抖音、淘宝等国内软件全部走直连，只把 AI 进程和相关域名送进专属代理。

**Q：登录 Claude 时跳转 Google 登录、绑卡（Stripe）或 KYC 身份认证链接，会不会漏真实 IP？**
A：这是非常容易踩的坑！我们做了双重覆盖：
1. **规则层**：所有规则文件已把 `accounts.google.com`、`oauth2.googleapis.com`、`withpersona.com`（KYC）、`stripe.com`/`stripe.network`（支付与验证）、`challenges.cloudflare.com`（人机验证）全部纳入 `AI-Guard`，与 AI 走**同一条出口线路**。
2. **电脑端最强做法**：做账号登录、Google 授权、绑卡或 KYC 时，直接用本仓库的隔离浏览器（`launchers/safe_browser.py`）打开——它整个浏览器进程强制锁死走同一代理且禁掉 WebRTC，无论页面跳转到什么未知第三方 KYC 域名都**100% 不会泄露真实 IP**！

**Q：支持哪些国家的节点？**
A：完全不限制！本工具没有任何写死的国家或线路，你在向导或 `config.json` 里填自己使用的节点组名或允许的国家代码即可。

**Q：除了 Claude，还能保护 ChatGPT、Cursor 或专用浏览器吗？**
A：可以！在 `config.json` 的 `targets.process_names` 里加上任何进程名，或在 `cmdline_keywords` 里加上专用浏览器的配置文件名（例如 `AI-Dedicated`），只会精准保护指定窗口，绝不误伤日常浏览器。

**Q：会不会收集我的隐私或联网上报？**
A：绝不。全部核心代码只有一个不到 500 行、零第三方依赖的 [`ai_ip_guard.py`](./ai_ip_guard.py)，完全开源可审计。除非你主动开启 `exit_ip` 校验，否则它只与你本机的代理端口/网卡通信，不会发任何外部网络请求。

---

## 免责声明

本工具仅用于帮助用户保护网络环境与账号安全，降低因代理意外断开导致的 IP 暴露风险。请严格遵守当地法律法规与各服务提供商的使用条款。

[English Documentation](./README_EN.md) | [MIT License](./LICENSE)
