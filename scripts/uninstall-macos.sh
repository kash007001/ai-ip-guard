#!/usr/bin/env bash
set -euo pipefail

INSTALL_BIN="${HOME}/.local/bin/ai-ip-guard"
PLIST_PATH="${HOME}/Library/LaunchAgents/com.ai-ip-guard.watchdog.plist"
UID_NUM="$(id -u)"

echo "[1/2] 停止并移除 LaunchAgent ..."
chflags nouchg "${PLIST_PATH}" 2>/dev/null || true
chflags nouchg "${INSTALL_BIN}" 2>/dev/null || true
launchctl bootout "gui/${UID_NUM}" "${PLIST_PATH}" 2>/dev/null || true
rm -f "${PLIST_PATH}"

echo "[2/2] 删除已安装的可执行文件..."
rm -f "${INSTALL_BIN}"

echo "[OK] 已卸载 AI IP Guard（配置文件 ~/.config/ai-ip-guard/config.json 已保留，如需清理请手动删除）。"
