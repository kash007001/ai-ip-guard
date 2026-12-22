#!/usr/bin/env bash
set -euo pipefail

TARGETS=(
  "${HOME}/.local/bin/ai-ip-guard"
  "${HOME}/.config/ai-ip-guard/config.json"
  "${HOME}/Library/LaunchAgents/com.ai-ip-guard.watchdog.plist"
)

for f in "${TARGETS[@]}"; do
  if [[ -f "${f}" ]]; then
    chflags nouchg "${f}" 2>/dev/null || true
    chmod u+w "${f}" 2>/dev/null || true
    echo "[UNLOCKED] ${f}"
  fi
done

echo "[OK] 防篡改锁已解除。"
