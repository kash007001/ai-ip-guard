# macOS 出站防火墙加固指南（LuLu + IPv6 防漏）

> **为什么需要防火墙层？**
> 后台守护脚本（`ai-ip-guard`）每 0.25 秒巡检一次；而**系统出站防火墙**工作在操作系统网络层，哪怕代理软件还没启动、或者守护脚本意外没运行，防火墙也能**从底层直接拦死 AI 软件直连公网**，形成“双保险”。

---

## 一、使用免费开源防火墙 LuLu（推荐）

[LuLu](https://objective-see.org/products/lulu.html) 是 macOS 上最知名的免费开源出站防火墙（Objective-See 出品，无订阅费）。

### 3 步配置（大白话版）

1. **安装并启用 LuLu**
   - 前往官网下载安装，或在终端运行：`brew install --cask lulu`
   - 按提示在 **系统设置 → 隐私与安全性** 中允许 LuLu 系统扩展并启用过滤。
2. **给 AI 软件添加“仅允许本地代理，禁止直连公网”规则**
   - 打开 LuLu → **Rules（规则）** → 点击左下角 **+** 添加规则：
     - **目标程序**：选择 `/Applications/Claude.app`（以及你用来跑 AI 的 CLI 程序或专用浏览器）；
     - **规则 1（放行本地代理）**：Endpoint Address 填 `127.0.0.1`（或你的局域网代理地址），Action 选 **Allow（允许）**；
     - **规则 2（拦截其他一切直连）**：Endpoint Address 填 `*`（所有其他地址），Action 选 **Block（阻止）**。
   - *提示*：如果你使用的是 **TUN 虚拟网卡模式**（如 Clash Verge TUN / Sing-box TUN），流量会由代理内核进程统一发出，建议同时在 LuLu 里确认放行你的代理核心（如 `verge-mihomo` / `sing-box`）。
3. **验证是否生效**
   - 临时关闭你的代理软件，打开 AI App；
   - 如果 LuLu 拦截了连接且 App 无法联网，说明底层物理拦截已生效！

---

## 二、关闭本机 IPv6 防止绕过代理泄露

很多国内宽带和手机热点会分配公网 IPv6 地址。如果你的代理节点只支持 IPv4，而电脑开启了 IPv6，AI 软件可能会直接通过 IPv6 连出去暴露真实地区！

### 一键检查与关闭方法（macOS）

- **图形界面**：打开 **系统设置 → 网络 → Wi-Fi（或以太网）→ 详细信息 → TCP/IP** → 将 **配置 IPv6** 改为 **仅本地链路 (Link-local only)**。
- **终端命令**：
  ```bash
  # 查看网络服务名（通常是 Wi-Fi）
  networksetup -listallnetworkservices

  # 将 Wi-Fi 的 IPv6 设为仅本地链路（防公网 IPv6 泄露）
  networksetup -setv6linklocal "Wi-Fi"
  ```
- 连上代理后，用浏览器访问 `https://test-ipv6.com` 验证不会泄露本地公网 IPv6。
