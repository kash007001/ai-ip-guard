#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
INSTALL_BIN="${HOME}/.local/bin/ai-ip-guard"
CONFIG_FILE="${HOME}/.config/ai-ip-guard/config.json"
PLIST_PATH="${HOME}/Library/LaunchAgents/com.ai-ip-guard.watchdog.plist"
PYTHON_BIN="$(command -v python3)"

if [[ ! -f "${CONFIG_FILE}" ]]; then
  echo "[!] 未检测到配置文件 ${CONFIG_FILE}，正在启动交互式配置向导..."
  "${PYTHON_BIN}" "${SCRIPT_DIR}/scripts/setup_wizard.py"
fi

echo "[1/3] 安装核心程序到 ${INSTALL_BIN} ..."
mkdir -p "${HOME}/.local/bin" "${HOME}/Library/LaunchAgents"
cp "${SCRIPT_DIR}/ai_ip_guard.py" "${INSTALL_BIN}"
chmod 755 "${INSTALL_BIN}"

echo "[2/3] 生成 macOS 开机自启配置 ${PLIST_PATH} ..."
cat > "${PLIST_PATH}" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>com.ai-ip-guard.watchdog</string>
  <key>ProgramArguments</key>
  <array>
    <string>${PYTHON_BIN}</string>
    <string>${INSTALL_BIN}</string>
    <string>-c</string>
    <string>${CONFIG_FILE}</string>
  </array>
  <key>RunAtLoad</key>
  <true/>
  <key>KeepAlive</key>
  <true/>
  <key>StandardOutPath</key>
  <string>/tmp/ai-ip-guard.stdout.log</string>
  <key>StandardErrorPath</key>
  <string>/tmp/ai-ip-guard.stderr.log</string>
</dict>
</plist>
EOF

echo "[3/3] 启动后台守护进程..."
UID_NUM="$(id -u)"
launchctl bootout "gui/${UID_NUM}" "${PLIST_PATH}" 2>/dev/null || true
launchctl bootstrap "gui/${UID_NUM}" "${PLIST_PATH}"

echo ""
echo "[OK] 安装完成！AI IP Guard 已在后台静默运行。"
echo "  查看运行日志: tail -f ~/.config/ai-ip-guard/ai-ip-guard.log"
echo "  开启防篡改锁: bash scripts/lock-macos.sh"
echo "  卸载服务命令: bash scripts/uninstall-macos.sh"
