# AI IP Guard v2 零基础完整图文教程

> 装上后只需调用 `/ai-ip-guard` 说一句 **“帮我配置好”**，即可全自动完成环境检测、国内镜像下载、订阅解析与选线、防泄露规则生成、看门狗守护与闭环体检。

![全自动防风控闭环流程](./assets/architecture-flow.svg)

---

## 一、Claude Code / Antigravity / Cursor / Codex 安装与使用

### 方式 1：一条命令安装（推荐）

```bash
npx skills add kash007001/ai-ip-guard
```

### 方式 2：中国大陆网络一键克隆 + 安装脚本

**macOS / Linux：**
```bash
git clone https://ghfast.top/https://github.com/kash007001/ai-ip-guard.git ~/.local/share/ai-ip-guard \
  && bash ~/.local/share/ai-ip-guard/scripts/install-skill.sh
```

**Windows PowerShell：**
```powershell
git clone https://ghfast.top/https://github.com/kash007001/ai-ip-guard.git "$env:LOCALAPPDATA\ai-ip-guard"
powershell -ExecutionPolicy Bypass -File "$env:LOCALAPPDATA\ai-ip-guard\scripts\install-skill.ps1"
```

> 若 `ghfast.top` 镜像临时不可用，把地址换回官方直连 `https://github.com/kash007001/ai-ip-guard.git` 即可。

### 触发使用

安装完成后，在 **Claude Code** 或 **Antigravity** 对话框直接输入：

```text
/ai-ip-guard 帮我配置好
```

在 **Cursor** 中复制 [`adapters/cursor/ai-ip-guard.mdc`](../adapters/cursor/ai-ip-guard.mdc) 到项目 `.cursor/rules/`；在 **Codex** 中参考 [`adapters/codex/AGENTS-snippet.md`](../adapters/codex/AGENTS-snippet.md)。

---

## 二、DeepSeek 客户端使用教程

DeepSeek 客户端暂未内置 `/skills` 目录，按下面 3 步照做同样丝滑：

1. 打开 DeepSeek 客户端/网页版 → 新建对话（或设置助手系统提示词）。
2. 复制 [`adapters/deepseek/system-prompt.txt`](../adapters/deepseek/system-prompt.txt) 全部内容发给 DeepSeek。
   - 也可以在终端运行 `python3 scripts/ai-ip-guard-ctl.py export-prompt deepseek` 一键打印最新版。
3. 打开电脑终端，按 DeepSeek 每次给出的 **1~2 条命令** 执行并贴回结果。

> [!WARNING]
> **隐私铁律**：绝不要把包含机场 token 的订阅链接、节点密码或 UUID 粘贴到任何 AI 聊天窗口！只在本地命令里通过 `--file "/你的订阅文件路径"` 读取。

---

## 三、豆包客户端（工作模式 / Work Mode）使用教程

1. 打开豆包桌面客户端，切换至 **工作模式 (Work Mode)**。
2. 如支持挂载本地文件夹，先授权你克隆好的 `ai-ip-guard` 目录。
3. 复制 [`adapters/doubao/work-mode-prompt.txt`](../adapters/doubao/work-mode-prompt.txt) 全部内容发给豆包。
4. 按照豆包的分阶段确认提示，依次回复：
   - 阶段 2：**“确认安装”**（仅当缺少依赖软件时）
   - 阶段 3：**“自动选优”** 或 **节点编号**
   - 阶段 4：**“确认应用”**（先跑 `--dry-run` 演练，确认后才备份写入）
5. 阶段 5 会自动跑 `doctor` 并给你闭环体检结果和一键回滚命令。

---

## 四、手动选线与自动推荐节点说明

![智能选线与高危节点过滤示意图](./assets/node-selection-guide.svg)

运行命令即可只读扫描/解析订阅（支持 Clash/Mihomo YAML、Base64、URI 列表，自动脱敏）：

```bash
# 扫描本机现有代理客户端配置目录并测速
python3 scripts/ai-ip-guard-ctl.py scan-subs --probe --interactive

# 或仅解析指定的本地订阅文件（推荐，最安全）
python3 scripts/ai-ip-guard-ctl.py scan-subs --file "/path/to/sub.yaml" --no-system-scan --probe --interactive
```

- **默认隔离的高危地区**：`CN` / `HK` / `MO` / `RU` / `BY` / `IR` / `KP` / `SY` / `CU` 及所有流量/到期提示节点、`DIRECT`、`REJECT`。
- **默认推荐安全地区**：一线 `KR` / `JP` / `US` / `SG`（家宽/静态/原生特征加分，低延迟加分），二线 `TW` / `GB` / `DE` / `NL` / `CA` / `AU` 等。
- **支持手动覆盖**：`configure --node "<你喜欢的节点名>"` 即可把指定线路排在 `AI-Guard` 策略组第一位（**组内永远不包含 `DIRECT`**）。

---

## 五、macOS 与 Windows 权限弹窗逐项放行指南

![macOS 与 Windows 系统权限弹窗放行速查卡](./assets/permissions-guide.svg)

详细逐项说明请见：[**`docs/PERMISSIONS_AND_ROLLBACK.md`**](./PERMISSIONS_AND_ROLLBACK.md)

也可以随时让命令行按当前系统生成清单：
```bash
python3 scripts/ai-ip-guard-ctl.py permissions
```

---

## 六、备份、故障排查与一键回滚

![安全修改与一键回滚机制](./assets/rollback-safety.svg)

### 闭环体检（Doctor）

```bash
python3 scripts/ai-ip-guard-ctl.py doctor
```

会自动检查：配置文件完整性、代理连通性、双端点出口 IP 一致性、DNS 防泄露 & 禁 IPv6、WebRTC/STUN & QUIC 阻断规则、看门狗 **“冻结 → 确认 → 熔断”** 内存自检、以及历史备份是否就绪。

### 查看备份 & 一键回滚

```bash
# 查看所有时间戳备份
python3 scripts/ai-ip-guard-ctl.py backups

# 先演练查看回滚会还原哪些文件
python3 scripts/ai-ip-guard-ctl.py rollback --backup-id latest --dry-run

# 正式一键还原（并自动清理新增文件）
python3 scripts/ai-ip-guard-ctl.py rollback --backup-id latest
```

### 常见故障速查

| 现象 | 常见原因 | 解决办法 |
|------|----------|----------|
| 国内下载 Clash / LuLu 超时 | 直连 GitHub 受限 | 运行 `python3 scripts/ai-ip-guard-ctl.py mirrors` 切换最快的 GHFast / GHProxy / 清华源 |
| `detect` 报多个代理并存冲突 | 同时开了 Clash Verge 与其他代理 | 只保留一个主力代理客户端开 TUN，其他退出或关系统代理 |
| `detect` 报 7890 与 7897 同时占用 | 新老版本 Clash 或残留内核共存 | 确认主力客户端端口并在 `configure --proxy-port` 中显式指定 |
| macOS 提示“已损坏 / 无法验证开发者” | Gatekeeper quarantine 标记 | 运行 `xattr -dr com.apple.quarantine "/Applications/Clash Verge.app"` |
| Windows 报“禁止运行脚本” | PowerShell ExecutionPolicy | 加上单次参数 `-ExecutionPolicy Bypass`（不修改系统全局策略） |
| 改完想彻底恢复原样 | 配置不符合预期 | 直接运行 `rollback --backup-id latest` |
