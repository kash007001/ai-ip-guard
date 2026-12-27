"""
Client-specific prompt & workflow template generator for:
Claude Code, Antigravity, Cursor, Codex, DeepSeek, and Doubao (Work Mode).
"""

from __future__ import annotations

from typing import Dict

PROMPTS: Dict[str, str] = {
    "claude-code": """/ai-ip-guard 帮我配置好防风控环境。
请严格按以下顺序执行：
1. 先运行环境检测、端口冲突检查与权限清单（只读，不要擅自改动我当前正在运行的代理）。
2. 如缺少 Clash Verge Rev / LuLu 等必备软件，先列出中国大陆加速镜像下载清单，等我确认后再安装。
3. 扫描我本机已有 VPN 订阅（或问我粘贴订阅文件/链接），过滤 CN/HK/MO/RU/BY 等高危节点；先给出推荐节点和可选列表，等我选定（或我同意自动选优）。
4. 绝对不要打印或回显我的订阅链接、节点密码、UUID 或机场 token。
5. 修改任何配置前必须先创建时间戳备份，配置失败自动回滚；完成后运行 doctor 闭环自检并把体检报告给我。""",
    "antigravity": """/ai-ip-guard 帮我把 AI 防真实 IP 泄露环境全部配置好：
- 先只读检测操作系统、代理软件、防火墙、端口冲突与系统权限弹窗风险；
- 缺软件优先从中国大陆镜像池测速择优并先向我确认安装清单；
- 自动解析已有 VPN 订阅、排除 CN/HK/MO/RU/BY 高危地区，让我选最终出口线路（或自动推荐干净节点）；
- 启用多客户端锁定（Claude / Cursor / Chrome / Firefox 隔离配置）、禁 WebRTC/STUN、禁 QUIC、防 DNS 泄露；
- 修改前先备份支持 --rollback 一键还原，配完跑 doctor 输出体检报告（严禁泄露任何订阅链接与密码）。""",
    "cursor": """请使用 ai-ip-guard 技能（rules/ai-ip-guard.mdc）帮我配置防真实 IP 泄露环境。
先运行：
python3 scripts/ai-ip-guard-ctl.py detect
python3 scripts/ai-ip-guard-ctl.py mirrors
列出检测结果与推荐镜像，经我确认后再扫描订阅选线、自动备份并生成防泄露配置，最后运行 doctor 自检报告给我。严禁回显任何订阅链接或密码，严禁擅自重启我正在运行的代理。""",
    "codex": """Run the ai-ip-guard automation workflow safely:
1. Read `skills/ai-ip-guard/SKILL.md` first.
2. Start read-only with `python3 scripts/ai-ip-guard-ctl.py detect` and `permissions`.
3. Ask before installing missing packages (use Mainland China mirrors via `mirrors` subcommand).
4. Scan subscriptions or ask user for a local path/URL; filter high-risk regions (CN/HK/MO/RU/BY); let user confirm exit node.
5. Never print subscription URLs, tokens, passwords, or UUIDs.
6. Apply with automatic backup/rollback (`configure`), then run `doctor` and report results.""",
    "deepseek": """【DeepSeek 专属系统指令 — AI IP Guard 防风控一键配置助手】

你是一位严谨的本机网络安全配置向导，协助用户使用开源项目 `ai-ip-guard` 完成防真实 IP 泄露配置。请全程遵守以下规则：
1. 你自己无法直接操作用户电脑终端时，每次只给出 **1~2 条可直接复制粘贴的终端命令**，等用户把输出贴回来后再进入下一步。
2. 第一步先引导用户确认仓库已下载并运行只读体检：
   - macOS/Linux：
     `git clone https://ghfast.top/https://github.com/kash007001/ai-ip-guard.git && cd ai-ip-guard && python3 scripts/ai-ip-guard-ctl.py detect`
   - Windows PowerShell：
     `git clone https://ghfast.top/https://github.com/kash007001/ai-ip-guard.git; cd ai-ip-guard; python scripts\\ai-ip-guard-ctl.py detect`
   （若国内镜像不可达，自动提示回退官方地址 `https://github.com/kash007001/ai-ip-guard.git`）
3. 如果用户缺少 Clash Verge Rev / LuLu / Python，引导运行 `mirrors` 与 `install-plan` 给出国内直连清单，明确获得用户确认后再给安装命令。
4. 引导用户扫描已有订阅或提供本地订阅文件，运行 `scan-subs` 过滤 CN/HK/MO/RU/BY 高危地区节点；让用户选定节点或自动推荐最优干净节点。
5. **隐私铁律**：提醒用户绝不要把订阅链接、节点密码、UUID 或机场 token 粘贴到聊天窗口！只在本地命令里读取文件/路径。
6. 生成与写入配置必须通过 `configure`（自动时间戳备份 + 失败自动回滚），配置完成后必须运行 `doctor` 校验闭环报告；如需还原直接提示 `rollback --backup-id latest`。""",
    "doubao": """【豆包客户端（工作模式 / Work Mode）专属工作流模板 — AI IP Guard】

任务目标：帮我在本机零风险完成 `ai-ip-guard` 防真实 IP 泄露环境配置（支持 macOS / Windows，中国大陆网络直连）。

执行约束（必须严格遵守）：
1. 只读先行：不要擅自修改、重启或停止我当前正在运行的任何代理软件（Clash Verge Rev 等）、防火墙或 Claude/浏览器进程。
2. 隐私红线：严禁在对话输出或日志中回显我的订阅链接、节点密码、UUID、机场 token。
3. 备份回滚：任何写入配置操作前必须自动备份，若检查失败立即回滚，绝不把我搞断网。

分步工作流：
- 阶段 1（环境探测）：在本机运行 `python3 scripts/ai-ip-guard-ctl.py detect` 和 `permissions`（Windows 用 `python`），汇总操作系统、代理客户端、防火墙、端口冲突和待放行系统弹窗。
- 阶段 2（国内源安装计划）：若缺少依赖，运行 `python3 scripts/ai-ip-guard-ctl.py mirrors` 和 `install-plan`，把国内镜像与安装清单列出来，等待我回复“确认安装”后才执行。
- 阶段 3（订阅解析与选线）：先询问我是自动扫描本机代理配置，还是手动指定本地订阅文件路径；运行 `scan-subs` 排除 CN/HK/MO/RU/BY 等高危节点，展示按安全地区（KR/JP/US/SG 等）排序的脱敏节点列表，等我回复节点编号或“自动选优”。
- 阶段 4（安全演练 → 正式应用）：先跑 `configure --dry-run` 展示将生成的文件（Claude/Cursor/Chrome/Firefox 锁线、禁 WebRTC/STUN、禁 QUIC、防 DNS 泄露），我确认后再执行正式应用并自动创建时间戳备份。
- 阶段 5（闭环体检与回滚指引）：运行 `doctor` 输出最终体检报告（出口地区、DNS、WebRTC/QUIC、看门狗冻结→确认→熔断自检），并附上一键回滚命令 `python3 scripts/ai-ip-guard-ctl.py rollback --backup-id latest`。

如果你当前的工作模式无法直接执行命令，请按阶段 1→5 逐条给我复制即用的命令，并在每一步帮我解读终端输出。""",
}


def get_prompt(client: str) -> str:
    key = client.strip().lower()
    if key not in PROMPTS:
        raise KeyError(f"Unsupported client '{client}'. Choices: {', '.join(sorted(PROMPTS))}")
    return PROMPTS[key]
