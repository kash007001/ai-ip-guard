# 各 AI 客户端快速接入速查卡

| 客户端 | 安装 / 接入方式 | 触发命令 / 操作 | 专用文件 |
|--------|-----------------|-----------------|----------|
| **Claude Code** | `npx skills add kash007001/ai-ip-guard` 或 `install-skill.sh` | `/ai-ip-guard 帮我配置好` | [`skills/ai-ip-guard/SKILL.md`](../skills/ai-ip-guard/SKILL.md) |
| **Antigravity** | `npx skills add kash007001/ai-ip-guard` 或 `install-skill.sh` | `/ai-ip-guard 帮我配置好` | [`skills/ai-ip-guard/SKILL.md`](../skills/ai-ip-guard/SKILL.md) |
| **Cursor** | 复制 `.mdc` 到项目 `.cursor/rules/` | 对话提到 `ai-ip-guard` | [`adapters/cursor/ai-ip-guard.mdc`](../adapters/cursor/ai-ip-guard.mdc) |
| **Codex** | 将片段追加至 `AGENTS.md` | 让 Codex 执行防风控配置 | [`adapters/codex/AGENTS-snippet.md`](../adapters/codex/AGENTS-snippet.md) |
| **DeepSeek 客户端** | 复制系统指令粘贴至对话 | 按每步 1~2 条命令交互 | [`adapters/deepseek/system-prompt.txt`](../adapters/deepseek/system-prompt.txt) |
| **豆包（工作模式）** | 切至工作模式粘贴工作流模板 | 分阶段回复确认即可 | [`adapters/doubao/work-mode-prompt.txt`](../adapters/doubao/work-mode-prompt.txt) |

也可随时通过 CLI 导出任意客户端提示词：

```bash
python3 scripts/ai-ip-guard-ctl.py export-prompt claude-code
python3 scripts/ai-ip-guard-ctl.py export-prompt antigravity
python3 scripts/ai-ip-guard-ctl.py export-prompt cursor
python3 scripts/ai-ip-guard-ctl.py export-prompt codex
python3 scripts/ai-ip-guard-ctl.py export-prompt deepseek
python3 scripts/ai-ip-guard-ctl.py export-prompt doubao
```
