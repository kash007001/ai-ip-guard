# 🌸 AI IP Guard 零基础图文使用说明（女生友好版）

> 开源地址：**[https://github.com/kash007001/ai-ip-guard](https://github.com/kash007001/ai-ip-guard)**
>
> 不用懂代码、不用怕把电脑弄坏。照着下面的图和步骤，一步一步点就行～

![AI IP Guard 小盾牌](./assets/girls-01-hero.svg)

---

## 一、这个工具是干嘛的？（10 秒听懂）

Claude 对网络地区特别敏感，**只要代理软件闪退、切回直连、或者网速卡了一下露出了国内 IP，哪怕只有 1 秒钟，账号就可能被封。**

`AI IP Guard` 就像给你的 Claude 穿了一件**「自动防护小外套」**：

![小盾牌 3 步保护原理](./assets/girls-02-how-it-works.svg)

- **平时正常聊天**：微信、抖音、淘宝依然走国内直连，一点也不卡；只有 Claude 和它登录/付款/验证用的域名走你的专属线路。
- **电脑偶尔卡一下**：它会先把 Claude **「冻住」**，冻住期间一个数据包都发不出去，等电脑缓过来自动解冻，**窗口不会闪退、聊天不会丢**。
- **代理真的断了**：它会立刻强行关掉 Claude，**宁可重开一次，绝不让真实 IP 漏出去**。

---

## 二、3 步上手（选你用的设备看就行）

### 🍎 苹果电脑（Mac）

1. 按 `Command + 空格`，输入「终端」打开黑色小窗口。
2. 复制下面 **3 行**粘贴进去，按回车：

```bash
git clone https://ghfast.top/https://github.com/kash007001/ai-ip-guard.git ~/ai-ip-guard
cd ~/ai-ip-guard
bash scripts/install-macos.sh
```

> 小贴士：如果提示 `ghfast.top` 连不上，把地址改成 `https://github.com/kash007001/ai-ip-guard.git` 再试一次就行。

3. 跟着中文提示选 `1/2/3`（你平时用的代理软件），完成后会自动在后台默默保护你，开机自动启动。

### 🪟 Windows 电脑

1. 先确认电脑装了 **Python 3**（安装时记得勾选 **`Add Python to PATH`**）。
2. 在开始菜单搜索 **PowerShell** 打开，复制粘贴下面 3 行回车：

```powershell
git clone https://ghfast.top/https://github.com/kash007001/ai-ip-guard.git "$env:LOCALAPPDATA\ai-ip-guard"
cd "$env:LOCALAPPDATA\ai-ip-guard"
powershell -ExecutionPolicy Bypass -File scripts\install-windows.ps1
```

### 📱 手机端（iPhone / 安卓）

手机系统不允许后台强杀 App，直接导入我们写好的防漏规则文件就行：
- **iPhone 小火箭（Shadowrocket）**：导入 [`mobile/shadowrocket-ai-guard.module`](../mobile/shadowrocket-ai-guard.module)
- **Clash / FlClash / Stash**：导入 [`mobile/clash-override.js`](../mobile/clash-override.js)（一键覆写）
- **安卓系统必开开关**：系统设置 → VPN → 点你代理软件旁边的齿轮 → 开启 **「始终开启 VPN」** + **「阻止未使用 VPN 的连接」**

👉 手机端超详细截图教程：[**`mobile/MOBILE_GUIDE.md`**](../mobile/MOBILE_GUIDE.md)

---

## 三、最近爆出的「Claude 桌面版隐私检测」怎么回事？我们防住了吗？

![网页版 vs 桌面版隐私对比](./assets/girls-03-web-vs-desktop.svg)

**先说大实话：这件事确实是真的！**
2026 年 12 月，安全研究者在旧版 Claude 桌面安装包里发现了一个隐藏检测模块（代号 **`umber-finch.bin`**），它会读取你的本机信息（设备 ID、时区、语言、用户名、代理软件痕迹、监听端口、hosts 文件、杀毒软件状态、以及窗口空闲/按键次数统计等）。Anthropic 官方后来承认这是反滥用测试，已叫停并在 **`20.3155.2`** 版本移除了这个文件。

### 我们的防风控做到了吗？
- **网络防漏（已做到）**：防漏真实 IP、防 DNS/IPv6/WebRTC/QUIC 旁路泄露、断线秒关、OAuth/Stripe/KYC 同线锁定。
- **桌面客户端读本机隐私（以前没管到，现在已加体检！）**：代理和防火墙**只能管流量往哪走，管不住软件自己读你电脑里的信息**。

### 现在怎么保护自己最安心？（已帮你做好一键检查）

1. **优先用「隔离浏览器网页版」**（最推荐！）
   浏览器自带沙箱，天然读不到你的设备指纹、代理软件和监听端口：
   ```bash
   python3 launchers/safe_browser.py --proxy http://127.0.0.1:7897
   ```
2. **如果你装了 Claude 桌面版，先跑一下我们新增的隐私体检**：
   ```bash
   python3 scripts/ai-ip-guard-ctl.py privacy-check
   ```
   - 看到 **`[PASS]`（版本 `>= 20.3155.2` 且无 `umber-finch.bin`）** → 安全，可以放心。
   - 看到 **`[WARN]` 或 `[FAIL]`** → 立刻去官网更新 Claude 桌面版到最新版！

---

## 四、以前被封过号、还在同一台电脑用？必须先清理旧环境！

![旧账号清理 4 步清单](./assets/girls-04-cleanup-steps.svg)

如果这台电脑之前登过被封的号，可能会留着旧的 **Cookie、缓存、登录态、窗口状态**。直接登录新号很容易被关联！

我们专门新增了一个**安全清理工具（默认只预览不乱删，真正清理前还会先帮你备份到安全文件夹，不怕误删）**：

### 第 1 步：彻底退出 Claude 桌面版和专用浏览器

### 第 2 步：先预览会清理哪些旧残留（不会删任何东西）
```bash
python3 scripts/ai-ip-guard-ctl.py cleanup
```
它会列出本机残留的：
- Claude 桌面端缓存与登录态
- Claude 临时更新缓存与日志
- `ai-ip-guard` 建的旧隔离浏览器配置（含旧 Cookie）
- Claude CLI 的临时缓存（**不会删你的 `settings.json` 规则和个人配置**）

### 第 3 步：确认没问题，正式清理（自动先隔离备份）
```bash
python3 scripts/ai-ip-guard-ctl.py cleanup --apply
```
> 如果你以前还用过 Claude 命令行工具（Claude Code），想把 `~/.claude.json` 的旧登录态也一起清掉，就在后面多加一个参数 `--include-cli-session`。

### 第 4 步：换干净线路 + 跑一次总检，全绿再登录新号！
```bash
python3 scripts/ai-ip-guard-ctl.py doctor
```
全部看到 `[PASS]` 就可以安心用隔离浏览器打开新账号啦～

> **温馨提示**：本工具只做正规的本地缓存/Cookie/登录态清理，**不会**去修改电脑硬件序列号或伪造系统 ID（那种做法违反条款且更容易触发二次风控）。如果是重度主力号，长期最稳的习惯是：**干净线路 + 固定地区 + 隔离浏览器 + 不混用旧邮箱/旧支付卡**。

---

## 五、平时每次打开前的小检查清单（10 秒搞定）

- [ ] 代理软件已经打开，并且模式是 **规则模式（Rule）**，节点不是 `DIRECT` 或高危地区
- [ ] **打开的是隔离浏览器**（`safe_browser.py`），而不是平时随便刷网页的浏览器
- [ ] 如果要用桌面版，确认版本已经是 **`>= 20.3155.2`**
- [ ] 不把包含密码/token 的**订阅链接发给任何 AI 聊天窗口**
- [ ] 改配置搞乱了别慌，随时运行一键还原：
  ```bash
  python3 scripts/ai-ip-guard-ctl.py rollback --backup-id latest
  ```

---

## 常见问题（Q&A）

**Q：清理缓存会把我的代码项目或电脑里的文档删掉吗？**
A：绝对不会！它只碰 Claude 自己的缓存/Cookie/日志和隔离浏览器目录，而且默认**先移到隔离备份文件夹**（`~/.config/ai-ip-guard/cleanup-backups/`），想找回随时能找回。

**Q：以后还要用桌面版，升级完还有风险吗？**
A：在 `20.3155.2` 版本中官方已经彻底移除了 `umber-finch.bin`。但从隐私角度来说，**网页版隔离浏览器永远比桌面端更安全**——网页端能做的日常聊天、写文案、看文件，都推荐优先用隔离浏览器。

**Q：我完全不想敲命令怎么办？**
A：如果你电脑里有 Claude Code / Antigravity / Cursor，直接装好技能包后说一句 **「`/ai-ip-guard` 帮我配置好」** 就会自动带你走完；或者把本手册链接发给 DeepSeek / 豆包工作模式，让它一步一步带你复制粘贴就行！
