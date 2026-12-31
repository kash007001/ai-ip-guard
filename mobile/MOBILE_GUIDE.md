# 手机端防真实 IP 泄露保姆级指南（iOS / Android 全通用）

> **先用两句大白话讲明白手机端和电脑端的区别：**
> 手机系统（iOS / Android）出于安全限制，不允许后台脚本去强制关闭另一个 App。
> 所以手机端最稳、最简单的防漏方案不是“杀 App”，而是 **“三道锁”**：
> 1. **熔断分流锁**：给 AI 建一个专属通道，一旦你的代理节点挂了，**直接断网报错（`REJECT`），绝对不回退直连（`DIRECT`）**！
> 2. **防绕过锁**：封掉 AI 域名的 **UDP 443（QUIC）** 和 **IPv6**，防止 App 偷偷绕过代理走直连。
> 3. **系统级断网锁**：开启系统的 **“按需连接 (iOS)”** 或 **“始终开启 VPN + 阻止未使用 VPN 的连接 (Android)”**。

> **国内 App 会不会变慢？（重要放心提示）**
> **不会！** 本仓库的所有规则都是**精准分流**（只接管 AI 域名，不碰微信、抖音、淘宝、地图等本地 App）。
> 只要确保两点，国内软件速度就和没开代理几乎一样快：
> - **iOS 小火箭**：首页「全局路由」必须选 **配置 (Config)**（**千万别选「代理」**，选「代理」才会让所有国内软件绕路变慢），且主配置保留常规国内直连规则（如 `GEOIP,CN,DIRECT`，机场订阅或小火箭默认配置自带）。
> - **Android**：代理软件选 **规则模式 (Rule)**（别选全局）；如果没开系统“阻止未使用 VPN 的连接”，也可以直接用 **分应用代理** 只勾选 AI App 和浏览器。

---

## 一、iOS 苹果手机（按你用的软件挑一个看，3 步搞定）

### 1. 小火箭（Shadowrocket）—— 最常见、最简单

1. **导入防漏模块或完整模板（二选一）**：
   - **已有成熟配置（推荐加模块）**：打开小火箭 → 底部点 **配置 (Config)** → 点 **模块 (Modules)** → 右上角 **+** → 导入本仓库的 [`shadowrocket-ai-guard.module`](./shadowrocket-ai-guard.module)（已修复 Shadowrocket `DEST-PORT` 语法，补齐 `claudeduet.com` 与 STUN/QUIC 阻断）。
   - **从零新建（推荐完整模板）**：直接隔空投送导入 [`shadowrocket-ai-guard.example.conf`](./shadowrocket-ai-guard.example.conf)（已内置国内低延迟 DNS `223.5.5.5 / 119.29.29.29` + `always-real-ip`、`PROXY` `url-test` 自动测速、`Social-Guard` 主备故障切换，以及防 DNS 污染规则）。
2. **绑定你的专属节点（关键！）**：
   - 在 **代理分组** 中为 `AI-Guard` 选中你的干净节点（**严禁包含 `DIRECT`**；同台 VPS 若同时有直连 TLS 与 CDN WebSocket 节点，**优先直连 TLS**，CDN WS 仅作个别蜂窝基站阻断时的应急备用）。
   - `Google-AI` 建议选 `PROXY`（YouTube / Google 搜索走日常高速节点；**Google 登录 OAuth 域名已单独硬锁 `AI-Guard`，不影响防风控**）。
   - 若使用完整模板，再给 `Social-Primary`（Meta / Muse / X 主出口）选一个稳定节点。
   - 首页 **全局路由 (Global Routing)** 选择 **配置 (Config)**。
3. **打开防断线与隧道开关（含 iOS 27 重要避坑）**：
   - **设置 (Settings) → 按需求连接 (On Demand)**：打开 **按需求连接**，并勾选 **始终开启 (Always On)**，按需求规则设为 `连接 → 任意`。
   - **设置 → 隧道 (Tunnel)**（**iOS 27 必看**）：
     - **强制路由**：**开**
     - **包括所有网络**：**关**（实测在 iOS 27 下开启会导致 Safari 报“已丢失网络连接”、代理/DNS 日志停在 `4.00K` 空跑！）
     - **包括本地网络**：**关**（保留隔空投送 / iPhone 镜像 / 局域网正常通信）
     - **包括 APNs / 蜂窝服务**：**关**
   - **设置 → UDP**：打开 **启用转发** 与 **禁用 STUN**（防 WebRTC 泄露真实 IP）。
   - **设置 → IPv6**：建议**关闭**。
   - **强烈建议：平时永远不要手动关闭小火箭总开关**（国内 App 在「配置」模式下走直连不卡网）。
4. **防手滑兜底（iPhone 自带「快捷指令」自动化）**：
   - 打开 **快捷指令 (Shortcuts) → 自动化 → `+`** → 选 **App** → 勾选你要保护的 AI App（如 **Claude**、**Claude Duet** 等）→ 选 **「已打开」** → 开启 **自动化**（关闭 **通知** 实现静默运行）→ 添加动作：搜索 **Shadowrocket** 选 **「启动 Shadowrocket」**。
   - *注意*：自动化在 App 启动瞬间触发，可能存在约 `0.5～1` 秒握手空窗期；因此最稳方案仍是配合第 3 步保持「始终开启 + 按需求连接」常驻开启，快捷指令作为第二道双保险。

---

### 2. Stash / FlClash / Clash 系（iOS & Android 通用）

最省事的方法是用我们准备好的 **一键覆写脚本**，不用自己去改订阅文件（订阅更新了规则也不会丢）：

- **方法 A（推荐，最简单）：使用覆写脚本**
  - 复制 [`clash-override.js`](./clash-override.js) 的内容，粘贴到 Clash Verge / FlClash / Clash Party 的 **覆写 (Override / Script)** 功能中启用即可。
  - 它会自动帮你：
    - 创建专属策略组 `AI-Guard`（默认兜底为 `REJECT`，绝不直连）；
    - 把所有 AI 域名顶置到规则最前面；
    - 拦截 AI 域名的 QUIC（UDP 443）流量。
- **方法 B：手动合并 YAML 规则**
  - 参考 [`clash-mihomo-ai-guard.yaml`](./clash-mihomo-ai-guard.yaml)，把里面的 `proxy-groups` 和 `rules` 复制到你的配置文件**最顶部**即可。

---

### 3. Surge / Loon / Quantumult X（iOS 进阶软件）

直接导入对应文件，并把策略组 `AI-Guard` 绑定到你的专属干净节点（备用选 `REJECT`，不选 `DIRECT`）：

- **Surge**：导入 [`surge-ai-guard.sgmodule`](./surge-ai-guard.sgmodule)
- **Loon**：导入 [`loon-ai-guard.plugin`](./loon-ai-guard.plugin)
- **Quantumult X**：在 `[filter_remote]` 或 `[filter_local]` 中引入 [`quantumult-x-ai-guard.snippet`](./quantumult-x-ai-guard.snippet)

---

## 二、Android 安卓手机（自带“核武器级”系统防漏开关！）

安卓手机其实比苹果更强，系统原生自带**真·断网熔断开关（Kill Switch）**，不需要任何代码，不管你用 **Clash Meta / FlClash / v2rayNG / Nekobox / Sing-box / Hiddify** 全部通用：

### 必做 2 步（30 秒搞定）：

1. **打开系统级熔断开关（最核心！）**：
   - 打开手机 **设置 → 网络和互联网（或更多连接）→ VPN**；
   - 点击你正在用的代理软件右侧的 **⚙️ 齿轮图标**；
   - 打开 **「始终开启 VPN (Always-on VPN)」**；
   - 打开 **「阻止未使用 VPN 的连接 (Block connections without VPN)」**！
   - **效果**：只要代理软件闪退、被杀后台、或者你手滑关了代理，手机立刻彻底断网，**100% 杜绝真实 IP 泄露**！
2. **配合规则使用**：
   - **Clash Meta / FlClash**：使用 [`clash-mihomo-ai-guard.yaml`](./clash-mihomo-ai-guard.yaml) 或 [`clash-override.js`](./clash-override.js)。
   - **Sing-box / Nekobox / Hiddify**：参考 [`sing-box-ai-guard.json`](./sing-box-ai-guard.json) 添加路由规则，并在软件设置里打开 **分应用代理（白名单模式）** 或 **全局路由**。
   - **v2rayNG**：在「路由设置 → 代理域名」中加入下面列出的 AI 域名，并在设置里**关闭「绕过局域网及大陆地址」以外的直连回退**，同时**关闭「启用 IPv6」**（如节点不支持）。

---

## 三、手机端最容易踩的 6 个“隐形漏 IP 坑”（务必检查！）

很多人明明挂了代理，账号还是被风控，90% 是栽在这 6 个细节上：

| # | 隐形坑 | 为什么会泄露 | 怎么关掉（大白话） |
|---|--------|--------------|--------------------|
| 1 | **QUIC（UDP 443）绕过** | 现代 App 和浏览器默认用 HTTP/3 (QUIC)，部分代理没接管 UDP 时会直接走本地网络直连！ | 用本仓库提供的模块/规则（已自动拦截 AI 的 UDP 443，强制降级走 TCP 代理）。 |
| 2 | **IPv6 泄露** | 国内运营商宽带和 5G 基本都给手机分配了公网 IPv6，如果代理节点只支持 IPv4，App 会直接走 IPv6 暴露真实 IP！ | 在代理软件设置里 **关闭 IPv6**（或开启「拦截 IPv6」），连上后用浏览器打开 `https://test-ipv6.com` 确认不漏本地 IPv6。 |
| 3 | **iOS 无线局域网助理** | 苹果手机 Wi-Fi 信号一弱，会自动偷偷切到蜂窝直连，可能短暂绕过代理。 | iPhone **设置 → 蜂窝网络** 滑到最底部 → 关闭 **「无线局域网助理 (Wi-Fi Assist)」**。 |
| 4 | **手机「私人 DNS」填了国内 DNS** | 在安卓「私人 DNS」或 iOS 描述文件里填了阿里/腾讯 DNS，会导致域名解析直接暴露你的真实地区。 | 安卓设置里把 **私人 DNS** 设为 **关闭** 或 **自动**，把 DNS 解析完全交给代理软件处理。 |
| 5 | **App 定位权限（GPS）** | IP 藏得再好，如果给了 App 定位权限，GPS 直接把真实经纬度发过去了。 | 手机设置 → 找到对应 AI App → 位置/定位权限设为 **「永不」**。 |
| 6 | **节点组选了 `DIRECT` 兜底** | 很多人习惯给策略组加个 `DIRECT` 备用，节点一波动就无缝直连了，本人完全没察觉！ | AI 专用策略组里**绝对禁止出现 `DIRECT`**，只能放「你的专属节点」+ `REJECT`！ |
| 7 | **Google 登录 / 支付 / KYC 跳转漏 IP** | 点“用 Google 登录”、绑卡（Stripe）或点开 KYC 链接时，如果这些域名走了别的节点甚至直连，会被风控判定 IP 不一致或泄露真实 IP！ | 本仓库所有手机规则已默认纳入 `accounts.google.com`、`withpersona.com`、`stripe.com`、`challenges.cloudflare.com` 等关联域名，统一走 `AI-Guard` 同一出口。 |

| 8 | **iOS 27「包括所有网络」导致断网** | 部分 iOS 27 版本开启隧道「包括所有网络」会导致 Safari 报“已丢失网络连接”，且小火箭代理/DNS 日志停在 `4.00K`。 | 小火箭 **设置 → 隧道**：改为 **强制路由：开、包括所有网络：关、包括本地网络：关**。 |
| 9 | **国内 DNS 污染海外搜索/翻译域名** | 使用 `223.5.5.5` 等国内 DNS 做分流时，`duckduckgo.com` 等未显式声明代理的域名可能在命中 `GEOIP,CN,DIRECT` 前被解析出污染 IP。 | 在 `GEOIP,CN,DIRECT` **之前**显式加上 `DOMAIN-SUFFIX,duckduckgo.com,PROXY` 等规则（详见 [`shadowrocket-ai-guard.example.conf`](./shadowrocket-ai-guard.example.conf)）。 |
| 10 | **蜂窝数据锁死 `4G`** | 运营商主力容量集中在 5G，手机「语音与数据」锁在 4G 时室内/拥堵区容易转圈掉速。 | iPhone **设置 → 蜂窝网络 → 当前流量卡 → 语音与数据** 改为 **`自动 5G`**。 |
| 11 | **`AI-Guard` 误选套 CDN 的 WS 备用节点** | 蜂窝网络连套 CDN 的 WebSocket 节点常绕路丢包，延迟往往是直连 TLS 的 2 倍。 | 确认后端为同一台自有 VPS 后，日常优先切回**直连 TLS** 节点；CDN WS 仅在个别基站阻断直连时临时应急。 |
| 12 | **国内 DoH 与 `Google-AI` 拖慢蜂窝体验** | 蜂窝弱网/切换基站时 DoH 反复 TLS 握手易卡顿；且普通 YouTube/Google 流量挤在 `AI-Guard` 会拉高延迟。 | 国内 `dns-server` 改用纯 UDP **`223.5.5.5, 119.29.29.29`**（海外/AI 域名仍走远端代理 DNS 不泄露），并将 `Google-AI` 设为 **`PROXY`**（登录 OAuth 已单独锁死 `AI-Guard`）。 |

---

## 四、怎么验证手机端真的防住了？（10 秒自测）

1. 连上代理，打开浏览器访问 `https://whoer.net` 或 `https://ipleak.net`，确认显示的 IP 和 DNS 都是你的代理节点地区，且没有漏出本地 IPv6。
2. **模拟断线测试（最关键）**：
   - 把 AI 策略组临时切到 `REJECT`（或者在安卓上关掉代理软件）；
   - 打开 AI App 或网页刷新一下；
   - **预期结果**：页面转圈报错 / 提示无网络连接（绝对不能正常加载出内容）。这就说明你的防漏锁生效了！测试完再切回你的专属节点即可。

---

## iOS / 手机端 Claude 客户端防后门与国内全系软件不卡顿清单

### 1. 网络层（已同步至 `shadowrocket-ai-guard.module`）
- **国内软件不卡顿**：微信 / 抖音 / 快手 / 小红书 / B站 / 淘宝 / 支付宝 / 京东 / 美团 / 高德 / 钉钉 / 飞书 / 腾讯会议等核心域名放行至 `DOMAIN-KEYWORD,stun.,REJECT` 之前，并放行 `GEOIP,CN` 的 `UDP/3478` 与 `UDP/5349`，同时在 `bypass-tun` 中排除国内大厂直连网段，绕开 iOS 50MB TUN 内存转发瓶颈。
- **公共 Wi-Fi 畅通**：`dns-server` 首位加 `system` + `dns-direct-system = true`（`proxy-dns-server` 仍锁死 `https://1.1.1.1/dns-query`），并在 `skip-proxy` / `always-real-ip` / `[Rule]` 顶部直连 `captive.apple.com`、`wiwide.net`、`wiwide.com`、`neverssl.com`。
- **防 UDP/QUIC 绕过**：封锁海外 STUN（3478/5349/19302/19305）及 `claude.ai`、`anthropic.com`、`accounts.google.com`、`statsig`、`datadog`、`sentry` 等域名的 `UDP/443`。

### 2. 系统隐私层（iOS 必设 5 项，防止 App 侧信道探测）
1. **定位服务**：设置 → 隐私与安全性 → 定位服务 → Claude → **永不**；
2. **本地网络**：设置 → Claude → 本地网络 → **关闭**；
3. **剪贴板读取**：设置 → Claude → 从其他 App 粘贴 → **拒绝**；
4. **时区一致**：设置 → 通用 → 日期与时间 → 关闭自动设置，手动选与专属节点一致的时区（如韩国节点选 `首尔`）；
5. **按需连接 (On Demand)**：在小火箭设置里开启 **按需连接**，防止锁屏唤醒或 Wi-Fi/5G 切换瞬间出现直连窗口。
