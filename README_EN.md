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
- **Six-Layer Defense-in-Depth**:
  1. **Outbound Firewall** ([`firewall/`](./firewall/)): macOS LuLu + IPv6 leak guide and Windows Defender Firewall lock/unlock scripts blocking direct public egress.
  2. **Pre-Launch Fail-Closed Gate** ([`launchers/safe_launch.py`](./launchers/safe_launch.py)): Verifies proxy health and optional `/cdn-cgi/trace` exit country/IP before starting any AI CLI/app.
  3. **Safe Browser Launcher** ([`launchers/safe_browser.py`](./launchers/safe_browser.py)): Isolated browser profile with enforced proxy and locked WebRTC (`disable_non_proxied_udp`).
  4. **Background Watchdog** ([`ai_ip_guard.py`](./ai_ip_guard.py)): Freeze-on-timeout, instant kill on leak, plus automatic `DELETE /connections` teardown on Clash/Mihomo.
  5. **Anti-Tamper Protection** ([`anti-tamper/`](./anti-tamper/)): Ready-to-use `permissions.deny` template for AI coding agents + OS-level immutable file lock scripts (`chflags uchg` on macOS, NTFS ACLs on Windows).
  6. **Mobile Fail-Closed Suite** ([`mobile/`](./mobile/)): Rules & guides for Shadowrocket, Clash/Mihomo/Stash, Surge, Loon, Quantumult X, Sing-box, and Android Always-On VPN.

## New in v2: `/ai-ip-guard` Automated Agent Skill

Install once and simply say `/ai-ip-guard 帮我配置好` (or "set up my anti-leak environment"):

```bash
npx skills add kash007001/ai-ip-guard
```

- **Multi-Client Support**: Claude Code, Antigravity, Cursor ([`adapters/cursor/ai-ip-guard.mdc`](./adapters/cursor/ai-ip-guard.mdc)), Codex ([`adapters/codex/AGENTS-snippet.md`](./adapters/codex/AGENTS-snippet.md)), DeepSeek ([`adapters/deepseek/`](./adapters/deepseek/README.md)), and Doubao Work Mode ([`adapters/doubao/`](./adapters/doubao/README.md)).
- **Mainland China Mirrors**: Built-in GitHub Release accelerators, Homebrew TUNA/USTC, and PyPI mirrors with latency ranking and official fallback (`python3 scripts/ai-ip-guard-ctl.py mirrors`).
- **Subscription Parsing & Risk Filtering**: Pure-stdlib Clash/Mihomo YAML, Base64, and proxy URI parser that filters `CN/HK/MO/RU/BY` high-risk regions, masks all credentials, and supports auto or manual exit-node selection.
- **Safety Guarantees**: Automatic timestamped backups, atomic writes, auto-rollback on failure (`rollback --backup-id latest`), port/co-existence conflict detection, OS permission checklists, and closed-loop `doctor` self-checks.
- **Illustrated Tutorials (Chinese)**: [`docs/TUTORIAL.md`](./docs/TUTORIAL.md) · [`docs/CLIENTS_SETUP.md`](./docs/CLIENTS_SETUP.md) · [`docs/PERMISSIONS_AND_ROLLBACK.md`](./docs/PERMISSIONS_AND_ROLLBACK.md).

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
