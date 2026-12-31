#!/usr/bin/env bash
# 一键卸载 macOS 全自动公共 Wi-Fi 登录守护

set -euo pipefail

if [[ "$(id -u)" -ne 0 ]]; then
  echo "请使用 sudo 运行：sudo bash $0" >&2
  exit 1
fi

PLIST="/Library/LaunchDaemons/com.ai-ip-guard.captive-auto.plist"
LABEL="system/com.ai-ip-guard.captive-auto"
INSTALL_DIR="/Library/Application Support/AIIPGuardCaptive"

launchctl bootout "$LABEL" >/dev/null 2>&1 || true
rm -f "$PLIST"
rm -rf "$INSTALL_DIR"
echo "✅ 已卸载 $LABEL 并清理安装目录。"
