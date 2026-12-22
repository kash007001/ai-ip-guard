# AI IP Guard

> **Cross-Platform AI Real-IP Leak Protection Suite (macOS / Windows / iOS / Android)**
>
> Proxy-Agnostic · Zero Dependencies · Freeze-on-Timeout (No False Kills) · Instant Kill on Real Leaks · Anti-AI-Tamper

[![Tests](https://github.com/kash007001/ai-ip-guard/actions/workflows/test.yml/badge.svg)](https://github.com/kash007001/ai-ip-guard/actions/workflows/test.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](./LICENSE)

[简体中文说明](./README.md)

---

## Key Features

- **Freeze-on-Timeout, Kill-on-Leak Engine**:
  - Definitive proxy failure (proxy down, TUN disabled, node switched to `DIRECT`/`REJECT`, or exit country drift) triggers an **instant kill** (`SIGKILL` / `TerminateProcess`) with zero leak window.
  - Transient health-check timeouts (e.g. heavy CPU load) immediately **suspend/freeze** target processes (`SIGSTOP` on macOS, `NtSuspendProcess` on Windows) so zero packets leave the machine while preserving open windows and chats. Resumes automatically on recovery, or kills after `N` consecutive timeouts (default `3`).
- **Works with ANY Proxy or VPN**:
  - `clash_api`: Clash Verge Rev, Clash Party, FlClash, Mihomo, Stash (Unix socket or HTTP + secret).
  - `proxy_port`: Any local HTTP/SOCKS5 proxy (V2Ray, Xray, Sing-box, Shadowsocks, Surge, v2rayN, Hiddify).
  - `tun_interface`: Any VPN/TUN interface (WireGuard, Tailscale, OpenVPN, Sing-box TUN, Clash TUN).
  - `exit_ip` (optional): Periodic exit-country verification against your own `allowed_countries` / `forbidden_countries`.
- **Mobile Ready (iOS & Android)**:
  - Fail-closed rule modules (`REJECT` fallback, never `DIRECT`) + QUIC (`UDP 443`) blocking for **Shadowrocket**, **Clash / Mihomo / Stash**, **Surge**, **Loon**, **Quantumult X**, and **Sing-box / Nekobox**, plus Android Always-On VPN kill-switch guide in [`mobile/MOBILE_GUIDE.md`](./mobile/MOBILE_GUIDE.md).
- **Anti-Tamper Protection**:
  - Ready-to-use `permissions.deny` template for AI coding agents ([`anti-tamper/`](./anti-tamper/)) + OS-level immutable file lock scripts (`chflags uchg` on macOS, NTFS ACLs on Windows).

## Quick Start

### macOS
```bash
git clone https://github.com/kash007001/ai-ip-guard.git
cd ai-ip-guard
bash scripts/install-macos.sh
```

### Windows (PowerShell)
```powershell
git clone https://github.com/kash007001/ai-ip-guard.git
cd ai-ip-guard
powershell -ExecutionPolicy Bypass -File scripts\install-windows.ps1
```

### Verify Without Killing Anything
```bash
python3 ai_ip_guard.py -c ~/.config/ai-ip-guard/config.json --check-once
python3 ai_ip_guard.py -c ~/.config/ai-ip-guard/config.json --dry-run -v
```

## License

MIT License — see [LICENSE](./LICENSE).
