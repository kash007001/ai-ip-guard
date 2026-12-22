#!/usr/bin/env bash
set -euo pipefail

# 给核心程序、配置文件和自启项加上系统级不可变锁 (chflags uchg)
# 防止 AI 编程助手或误操作修改/删除保护脚本

TARGETS=(
  "${HOME}/.local/bin/ai-ip-guard"
  "${HOME}/.config/ai-ip-guard/config.json"
  "${HOME}/Library/LaunchAgents/com.ai-ip-guard.watchdog.plist"
)

for f in "${TARGETS[@]}"; do
  if [[ -f "${f}" ]]; then
    chmod 555 "${f}" 2>/dev/null || chmod 444 "${f}"
    chflags uchg "${f}"
    echo "[LOCKED] ${f}"
  fi
done

echo ""
echo "[OK] 防篡改锁已开启！以后如需修改配置，请先运行: bash scripts/unlock-macos.sh"
