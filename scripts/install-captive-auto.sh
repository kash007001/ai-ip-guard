#!/usr/bin/env bash
# 一键安装 macOS 零点击全自动公共 Wi-Fi 登录守护（无需 sudoers 免密规则）
# 运行方式：sudo bash scripts/install-captive-auto.sh

set -euo pipefail

if [[ "$(id -u)" -ne 0 ]]; then
  echo "请使用 sudo 运行：sudo bash $0" >&2
  exit 1
fi

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
INSTALL_DIR="/Library/Application Support/AIIPGuardCaptive"
PLIST="/Library/LaunchDaemons/com.ai-ip-guard.captive-auto.plist"
LABEL="system/com.ai-ip-guard.captive-auto"

mkdir -p "$INSTALL_DIR"
cp "$SCRIPT_DIR/captive-auto-daemon.py" "$INSTALL_DIR/captive-auto-daemon.py"
chmod 755 "$INSTALL_DIR/captive-auto-daemon.py"
chown root:wheel "$INSTALL_DIR/captive-auto-daemon.py"

cat > "$PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>com.ai-ip-guard.captive-auto</string>
  <key>ProgramArguments</key>
  <array>
    <string>/usr/bin/python3</string>
    <string>${INSTALL_DIR}/captive-auto-daemon.py</string>
  </array>
  <key>RunAtLoad</key>
  <true/>
  <key>KeepAlive</key>
  <true/>
  <key>StandardOutPath</key>
  <string>/var/log/ai-ip-guard-captive.log</string>
  <key>StandardErrorPath</key>
  <string>/var/log/ai-ip-guard-captive.log</string>
</dict>
</plist>
EOF

chown root:wheel "$PLIST"
chmod 644 "$PLIST"

launchctl bootout "$LABEL" >/dev/null 2>&1 || true
launchctl bootstrap system "$PLIST"
echo "✅ 已安装并启动全自动公共 Wi-Fi 登录守护：$LABEL"
echo "   日志位置：/var/log/ai-ip-guard-captive.log"
echo "   卸载方法：sudo bash $SCRIPT_DIR/uninstall-captive-auto.sh"
