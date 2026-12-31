#!/usr/bin/env python3
"""
AI IP Guard — macOS Zero-Click Captive Portal & Stale-Route Auto-Daemon
(Run as root via LaunchDaemon; NO passwordless sudoers required.)

Features:
1. Detects DHCP gateway changes on Wi-Fi (en0) and automatically purges stale
   static host routes (UGHS) pointing to previous gateways (fixes WeChat/Douyin
   "No Network" after switching Wi-Fi).
2. When a new Wi-Fi blocks public internet (captive portal detected), temporarily
   suspends PF, dnsguard, Clash TUN, suppresses Clash Verge Proxy Guard, sets
   Wi-Fi DNS to Empty (router DHCP), opens Safari to the 302 redirect URL or
   http://neverssl.com, polls until connectivity returns ("Success"), and
   automatically restores ALL protections in exact reverse order.
3. Never weakens Claude / Chrome / Firefox rules (ensure LuLu blocks Claude to
   loopback + 198.18/19.x.x only).
"""

from __future__ import annotations

import json
import os
import pwd
import re
import signal
import subprocess
import sys
import time
import urllib.request
from pathlib import Path
from typing import Optional

WIFI_SERVICE = os.environ.get("CAPTIVE_WIFI_SERVICE", "Wi-Fi")
WIFI_IF = os.environ.get("CAPTIVE_WIFI_IF", "en0")
CONSOLE_USER = os.environ.get("CAPTIVE_CONSOLE_USER", "")
DNSGUARD_PLIST = "/Library/LaunchDaemons/com.muse.dnsguard.plist"
DNSGUARD_LABEL = "system/com.muse.dnsguard"
PF_CONF = "/etc/pf.conf"
LOG_PATH = Path("/var/log/ai-ip-guard-captive.log")
POLL_INTERVAL = 5.0
AUTH_TIMEOUT = 180.0
COOLDOWN_SEC = 180.0

_last_gw: Optional[str] = None
_last_portal_attempt: dict[str, float] = {}
_stopping = False


def log(msg: str) -> None:
    ts = time.strftime("%Y-%m-%d %H:%M:%S")
    line = f"[{ts}] {msg}\n"
    try:
        with LOG_PATH.open("a", encoding="utf-8") as f:
            f.write(line)
    except Exception:
        pass
    sys.stderr.write(line)


def run(cmd: list[str], timeout: float = 10.0) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)
    except Exception as exc:
        return subprocess.CompletedProcess(cmd, returncode=1, stdout="", stderr=str(exc))


def get_console_user() -> tuple[str, int]:
    if CONSOLE_USER:
        try:
            pw = pwd.getpwnam(CONSOLE_USER)
            return CONSOLE_USER, pw.pw_uid
        except KeyError:
            pass
    res = run(["/usr/bin/stat", "-f", "%Su", "/dev/console"])
    user = (res.stdout or "").strip()
    if user and user != "root" and user != "loginwindow":
        try:
            return user, pwd.getpwnam(user).pw_uid
        except KeyError:
            pass
    return "", -1


def get_dhcp_gateway(iface: str) -> str:
    res = run(["/usr/sbin/ipconfig", "getpacket", iface])
    if res.returncode != 0:
        return ""
    m = re.search(r"router\s*\([^)]+\):\s*\{([^}]+)\}", res.stdout)
    if not m:
        return ""
    return m.group(1).split(",")[0].strip()


def purge_stale_routes(iface: str, current_gw: str) -> int:
    if not current_gw:
        return 0
    res = run(["/usr/sbin/netstat", "-rn", "-f", "inet"])
    if res.returncode != 0:
        return 0
    deleted = 0
    for line in res.stdout.splitlines():
        parts = line.split()
        if len(parts) < 4:
            continue
        dest, gw, flags, dev = parts[0], parts[1], parts[2], parts[3]
        if dev != iface or "S" not in flags:
            continue
        if not re.match(r"^\d{1,3}(?:\.\d{1,3}){3}$", gw):
            continue
        if gw == current_gw:
            continue
        r = run(["/sbin/route", "-n", "delete", "-host", dest])
        if r.returncode == 0:
            deleted += 1
    if deleted:
        log(f"Cleaned {deleted} stale static routes on {iface} (current gw={current_gw})")
    return deleted


def mihomo_socket(uid: int) -> Optional[Path]:
    if uid < 0:
        return None
    p = Path(f"/var/run/clash-verge-service/users/{uid}/verge-mihomo.sock")
    return p if p.exists() else None


def get_tun_enabled(sock: Optional[Path]) -> bool:
    if not sock:
        return False
    res = run(["/usr/bin/curl", "-s", "--max-time", "2", "--unix-socket", str(sock), "http://localhost/configs"])
    if res.returncode != 0:
        return False
    try:
        return bool(json.loads(res.stdout).get("tun", {}).get("enable", False))
    except Exception:
        return False


def set_tun_enabled(sock: Optional[Path], enabled: bool) -> None:
    if not sock:
        return
    body = json.dumps({"tun": {"enable": enabled}})
    run(
        [
            "/usr/bin/curl",
            "-s",
            "--max-time",
            "3",
            "--unix-socket",
            str(sock),
            "-X",
            "PATCH",
            "-H",
            "Content-Type: application/json",
            "-d",
            body,
            "http://localhost/configs",
        ]
    )


def get_proxy_state(service: str) -> dict[str, bool]:
    return {
        "web": "Enabled: Yes" in run(["/usr/sbin/networksetup", "-getwebproxy", service]).stdout,
        "secure": "Enabled: Yes" in run(["/usr/sbin/networksetup", "-getsecurewebproxy", service]).stdout,
        "socks": "Enabled: Yes" in run(["/usr/sbin/networksetup", "-getsocksfirewallproxy", service]).stdout,
    }


def set_proxy_state(service: str, web: bool, secure: bool, socks: bool) -> None:
    run(["/usr/sbin/networksetup", "-setwebproxystate", service, "on" if web else "off"])
    run(["/usr/sbin/networksetup", "-setsecurewebproxystate", service, "on" if secure else "off"])
    run(["/usr/sbin/networksetup", "-setsocksfirewallproxystate", service, "on" if socks else "off"])


def get_dns_servers(service: str) -> list[str]:
    out = run(["/usr/sbin/networksetup", "-getdnsservers", service]).stdout.strip()
    if not out or "aren't any DNS" in out:
        return []
    return [line.strip() for line in out.splitlines() if line.strip()]


def flush_dns() -> None:
    run(["/usr/bin/dscacheutil", "-flushcache"])
    run(["/usr/bin/killall", "-HUP", "mDNSResponder"])


def check_captive_success(iface: str, use_proxy: bool = False) -> bool:
    cmd = ["/usr/bin/curl", "-s", "--max-time", "4"]
    if use_proxy:
        cmd += ["-x", "http://127.0.0.1:7897"]
    else:
        cmd += ["--noproxy", "*", "--interface", iface]
    cmd.append("http://captive.apple.com/hotspot-detect.html")
    res = run(cmd, timeout=6.0)
    return "<TITLE>Success</TITLE>" in res.stdout


def detect_portal_url(iface: str) -> str:
    for probe in ("http://captive.apple.com/hotspot-detect.html", "http://neverssl.com/"):
        res = run(
            ["/usr/bin/curl", "-sI", "--max-time", "4", "--noproxy", "*", "--interface", iface, probe],
            timeout=6.0,
        )
        for line in res.stdout.splitlines():
            if line.lower().startswith("location:"):
                loc = line.split(":", 1)[1].strip()
                if loc.startswith("http"):
                    return loc
    return "http://neverssl.com"


def open_safari_as_user(user: str, uid: int, url: str) -> None:
    if not user or uid < 0:
        return
    run(["/bin/launchctl", "asuser", str(uid), "/usr/bin/sudo", "-u", user, "/usr/bin/open", "-a", "Safari", url])
    run(
        [
            "/bin/launchctl",
            "asuser",
            str(uid),
            "/usr/bin/sudo",
            "-u",
            user,
            "/usr/bin/osascript",
            "-e",
            'tell application "Safari" to activate',
        ]
    )


def handle_captive_portal(gw: str) -> None:
    user, uid = get_console_user()
    sock = mihomo_socket(uid)
    prev_tun = get_tun_enabled(sock)
    prev_proxy = get_proxy_state(WIFI_SERVICE)
    prev_dns = get_dns_servers(WIFI_SERVICE)

    log(f"Portal detected on gw={gw}; suspending PF/dnsguard/TUN/proxy (user={user}, prev_tun={prev_tun})")
    try:
        run(["/usr/bin/killall", "Captive Network Assistant"])
        if Path(DNSGUARD_PLIST).exists():
            run(["/bin/launchctl", "bootout", DNSGUARD_LABEL])
        run(["/sbin/pfctl", "-d"])
        if prev_tun:
            set_tun_enabled(sock, False)
        set_proxy_state(WIFI_SERVICE, False, False, False)
        run(["/usr/sbin/networksetup", "-setdnsservers", WIFI_SERVICE, "Empty"])
        flush_dns()

        target = detect_portal_url(WIFI_IF)
        log(f"Opening Safari to portal URL: {target}")
        open_safari_as_user(user, uid, target)

        start = time.monotonic()
        while not _stopping and (time.monotonic() - start) < AUTH_TIMEOUT:
            # Keep suppressing Clash Verge Proxy Guard every cycle
            set_proxy_state(WIFI_SERVICE, False, False, False)
            if check_captive_success(WIFI_IF, use_proxy=False):
                log(f"Captive portal login succeeded on gw={gw}!")
                break
            time.sleep(2.5)
    finally:
        log("Restoring PF / dnsguard / DNS / Clash TUN / system proxy...")
        run(["/sbin/pfctl", "-e", "-f", PF_CONF])
        if Path(DNSGUARD_PLIST).exists():
            run(["/bin/launchctl", "bootstrap", "system", DNSGUARD_PLIST])
        if Path("/usr/local/libexec/muse-dns-guard.sh").exists():
            run(["/usr/local/libexec/muse-dns-guard.sh"])
        if prev_dns:
            run(["/usr/sbin/networksetup", "-setdnsservers", WIFI_SERVICE, *prev_dns])
        flush_dns()
        if prev_tun:
            set_tun_enabled(sock, True)
        set_proxy_state(WIFI_SERVICE, prev_proxy["web"], prev_proxy["secure"], prev_proxy["socks"])
        log("All protections restored.")


def main() -> int:
    global _last_gw, _stopping

    def _on_signal(_signum, _frame):
        global _stopping
        _stopping = True

    signal.signal(signal.SIGTERM, _on_signal)
    signal.signal(signal.SIGINT, _on_signal)

    log("AI IP Guard captive-auto daemon started.")
    while not _stopping:
        gw = get_dhcp_gateway(WIFI_IF)
        if gw:
            if gw != _last_gw:
                log(f"DHCP gateway changed: {_last_gw} -> {gw}")
                purge_stale_routes(WIFI_IF, gw)
                _last_gw = gw

            # Check connectivity via Clash proxy first; only trigger portal flow if blocked
            if not check_captive_success(WIFI_IF, use_proxy=True):
                now = time.monotonic()
                last_try = _last_portal_attempt.get(gw, 0.0)
                if (now - last_try) >= COOLDOWN_SEC:
                    _last_portal_attempt[gw] = now
                    handle_captive_portal(gw)
        time.sleep(POLL_INTERVAL)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
