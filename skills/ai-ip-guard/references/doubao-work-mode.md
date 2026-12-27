# 豆包客户端（工作模式 / Work Mode）专属适配指引

在豆包桌面端开启**工作模式（Work Mode）**后，可以将下方模板直接作为任务说明发给豆包。模板已针对工作模式的“分阶段确认 + 安全边界 + 本机执行/命令引导双兼容”做过专门优化。

## 操作步骤

1. 打开豆包客户端，切换到 **工作模式 (Work Mode)**。
2. 若豆包工作模式支持挂载本地目录，先选中你克隆好的 `ai-ip-guard` 文件夹（国内加速克隆：`git clone https://ghfast.top/https://github.com/kash007001/ai-ip-guard.git`）。
3. 复制下方工作流模板发送给豆包，在每个阶段回复 **“确认安装” / 节点编号 / “确认应用”** 即可稳妥完成全流程。

## 复制即用工作流模板

```text
【豆包客户端（工作模式 / Work Mode）专属工作流模板 — AI IP Guard】

任务目标：帮我在本机零风险完成 `ai-ip-guard` 防真实 IP 泄露环境配置（支持 macOS / Windows，中国大陆网络直连）。

执行约束（必须严格遵守）：
1. 只读先行：不要擅自修改、重启或停止我当前正在运行的任何代理软件（Clash Verge Rev 等）、防火墙或 Claude/浏览器进程。
2. 隐私红线：严禁在对话输出或日志中回显我的订阅链接、节点密码、UUID、机场 token。
3. 备份回滚：任何写入配置操作前必须自动备份，若检查失败立即回滚，绝不把我搞断网。

分步工作流：
- 阶段 1（环境探测）：运行 `python3 scripts/ai-ip-guard-ctl.py detect` 和 `permissions`（Windows 用 `python`），汇总操作系统、代理客户端、防火墙、端口冲突和待放行系统弹窗。
- 阶段 2（国内源安装计划）：若缺依赖，运行 `mirrors` 与 `install-plan` 列出国内镜像与安装清单，等我回复“确认安装”后再执行。
- 阶段 3（订阅解析与选线）：先问我是自动扫描本机配置还是指定本地订阅文件路径；运行 `scan-subs` 过滤 CN/HK/MO/RU/BY 高危节点，展示脱敏后的候选节点，等我回复编号或“自动选优”。
- 阶段 4（演练 → 正式应用）：先跑 `configure --dry-run` 预览改动（Claude/Cursor/Chrome/Firefox 锁线、禁 WebRTC/STUN、禁 QUIC、防 DNS 泄露），我确认后再正式执行并创建时间戳备份。
- 阶段 5（闭环体检与回滚指引）：运行 `doctor` 输出最终体检报告，并附上 `python3 scripts/ai-ip-guard-ctl.py rollback --backup-id latest`。

如果你当前模式无法直接执行本机命令，请按阶段 1→5 逐条给我复制即用的命令，并在每步帮我解读输出。
```
