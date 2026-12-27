#!/usr/bin/env bash
set -euo pipefail

# Install ai-ip-guard skill into detected AI client skill directories (macOS / Linux).
# Safe: copies only skill files; never modifies proxy, firewall, or running apps.

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SKILL_SRC="${REPO_ROOT}/skills/ai-ip-guard"

if [[ ! -f "${SKILL_SRC}/SKILL.md" ]]; then
  echo "[ERROR] 未找到 Skill 源码: ${SKILL_SRC}/SKILL.md" >&2
  exit 1
fi

TARGETS=(
  "${HOME}/.claude/skills/ai-ip-guard"
  "${HOME}/.gemini/config/skills/ai-ip-guard"
  "${HOME}/.codex/skills/ai-ip-guard"
)

if [[ -n "${AI_IP_GUARD_SKILL_DEST:-}" ]]; then
  TARGETS=("${AI_IP_GUARD_SKILL_DEST}")
fi

installed=0
for dest in "${TARGETS[@]}"; do
  parent="$(dirname "${dest}")"
  if [[ -n "${AI_IP_GUARD_SKILL_DEST:-}" || -d "$(dirname "${parent}")" || "${dest}" == *"/.claude/"* ]]; then
    mkdir -p "${parent}"
    rm -rf "${dest}"
    cp -R "${SKILL_SRC}" "${dest}"
    echo "[INSTALLED] ${dest}"
    installed=$((installed + 1))
  fi
done

echo ""
echo "[OK] 已安装 ${installed} 个客户端 Skill 目录！"
echo "现在打开 Claude Code / Antigravity / Codex，输入: /ai-ip-guard 帮我配置好"
echo "提示: 若在其他目录触发，可设置环境变量 AI_IP_GUARD_HOME=\"${REPO_ROOT}\""
