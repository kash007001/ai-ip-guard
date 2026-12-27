# 多端 AI 客户端一键安装指引

## 1. 标准 Skills CLI（推荐，兼容 Claude Code / Cursor / Codex / Antigravity 等）

```bash
npx skills add kash007001/ai-ip-guard
```

安装完成后，在对话中直接输入：
```text
/ai-ip-guard 帮我配置好
```

## 2. 单条命令离线/国内镜像安装脚本

### macOS / Linux
```bash
git clone https://ghfast.top/https://github.com/kash007001/ai-ip-guard.git ~/.local/share/ai-ip-guard \
  && bash ~/.local/share/ai-ip-guard/scripts/install-skill.sh
```
（若镜像不可达，将克隆地址换回 `https://github.com/kash007001/ai-ip-guard.git`）

### Windows PowerShell
```powershell
git clone https://ghfast.top/https://github.com/kash007001/ai-ip-guard.git "$env:LOCALAPPDATA\ai-ip-guard"
powershell -ExecutionPolicy Bypass -File "$env:LOCALAPPDATA\ai-ip-guard\scripts\install-skill.ps1"
```

## 3. 各客户端安装位置说明

| AI 客户端 | Skill / 规则安装位置 | 触发方式 |
|-----------|----------------------|----------|
| **Claude Code** | `~/.claude/skills/ai-ip-guard` | 输入 `/ai-ip-guard 帮我配置好` |
| **Antigravity** | `~/.gemini/config/skills/ai-ip-guard` | 输入 `/ai-ip-guard 帮我配置好` |
| **Cursor** | 项目 `.cursor/rules/ai-ip-guard.mdc` | 引用 `adapters/cursor/ai-ip-guard.mdc` |
| **Codex** | 项目 `AGENTS.md` 或 `~/.codex/skills/ai-ip-guard` | 参考 `adapters/codex/AGENTS-snippet.md` |
| **DeepSeek 客户端** | 无需插件目录，直接粘贴系统指令 | 见 `deepseek-system-prompt.md` |
| **豆包客户端（工作模式）** | 无需插件目录，直接粘贴工作流模板 | 见 `doubao-work-mode.md` |
