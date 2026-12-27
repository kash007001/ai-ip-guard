"""
System, dependency, proxy client, firewall, port conflict & co-existence detector.
Read-only by design: never modifies, restarts, reloads, or stops any live process.
Supports dependency injection so unit tests & CI never depend on host state.
"""

from __future__ import annotations

import ctypes
import os
import platform
import shutil
import socket
import subprocess
import sys
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

COMMON_PROXY_PORTS: List[Tuple[int, str]] = [
    (7890, "Clash / Mihomo 混合端口 (默认)"),
    (7891, "Clash SOCKS5 端口"),
    (7897, "Clash Verge Rev 混合端口 (新版默认)"),
    (9090, "Clash / Mihomo 外部控制 API"),
    (9097, "Clash Verge Rev 外部控制 API"),
    (10808, "v2rayN / Xray SOCKS5 端口"),
    (10809, "v2rayN / Xray HTTP 端口"),
    (6152, "Surge HTTP 代理端口"),
    (6153, "Surge SOCKS5 代理端口"),
    (2080, "Nekoray / Sing-box 常见端口"),
    (2081, "Nekoray / Sing-box HTTP 端口"),
]

# Client detection metadata (names checked read-only via app paths / binaries / process names).
PROXY_CLIENT_SPECS: List[Dict[str, Any]] = [
    {
        "id": "clash-verge-rev",
        "name": "Clash Verge Rev",
        "macos_apps": ["/Applications/Clash Verge.app"],
        "windows_paths": [
            r"%ProgramFiles%\Clash Verge\clash-verge.exe",
            r"%LOCALAPPDATA%\Programs\Clash Verge\clash-verge.exe",
        ],
        "binaries": ["clash-verge", "verge-mihomo"],
        "process_keywords": ["clash-verge", "verge-mihomo", "clash verge"],
    },
    {
        "id": "clash-party",
        "name": "Clash Party / Mihomo Party",
        "macos_apps": ["/Applications/Clash Party.app", "/Applications/Mihomo Party.app"],
        "windows_paths": [
            r"%ProgramFiles%\Mihomo Party\Mihomo Party.exe",
            r"%LOCALAPPDATA%\Programs\mihomo-party\Mihomo Party.exe",
        ],
        "binaries": ["mihomo-party"],
        "process_keywords": ["mihomo party", "clash party"],
    },
    {
        "id": "flclash",
        "name": "FlClash",
        "macos_apps": ["/Applications/FlClash.app"],
        "windows_paths": [r"%ProgramFiles%\FlClash\FlClash.exe"],
        "binaries": ["flclash"],
        "process_keywords": ["flclash"],
    },
    {
        "id": "mihomo",
        "name": "Mihomo 内核",
        "macos_apps": [],
        "windows_paths": [],
        "binaries": ["mihomo", "clash-meta"],
        "process_keywords": ["mihomo"],
    },
    {
        "id": "sing-box",
        "name": "Sing-box",
        "macos_apps": ["/Applications/SFM.app", "/Applications/sing-box.app"],
        "windows_paths": [r"%ProgramFiles%\sing-box\sing-box.exe"],
        "binaries": ["sing-box"],
        "process_keywords": ["sing-box"],
    },
    {
        "id": "surge",
        "name": "Surge",
        "macos_apps": ["/Applications/Surge.app"],
        "windows_paths": [],
        "binaries": ["surge-cli"],
        "process_keywords": ["surge"],
    },
    {
        "id": "v2rayn",
        "name": "v2rayN",
        "macos_apps": ["/Applications/v2rayN.app"],
        "windows_paths": [r"%USERPROFILE%\v2rayN\v2rayN.exe", r"%ProgramFiles%\v2rayN\v2rayN.exe"],
        "binaries": ["v2rayn"],
        "process_keywords": ["v2rayn"],
    },
]

# Known protected AI/browser clients users may want to lock.
AI_CLIENT_SPECS: List[Dict[str, Any]] = [
    {
        "id": "claude-desktop",
        "name": "Claude 桌面端",
        "macos_apps": ["/Applications/Claude.app"],
        "windows_paths": [r"%LOCALAPPDATA%\AnthropicClaude\claude.exe"],
        "binaries": [],
    },
    {
        "id": "claude-cli",
        "name": "Claude Code CLI",
        "macos_apps": [],
        "windows_paths": [],
        "binaries": ["claude"],
    },
    {
        "id": "cursor",
        "name": "Cursor",
        "macos_apps": ["/Applications/Cursor.app"],
        "windows_paths": [r"%LOCALAPPDATA%\Programs\cursor\Cursor.exe"],
        "binaries": ["cursor"],
    },
    {
        "id": "chrome",
        "name": "Google Chrome",
        "macos_apps": ["/Applications/Google Chrome.app"],
        "windows_paths": [
            r"%ProgramFiles%\Google\Chrome\Application\chrome.exe",
            r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe",
        ],
        "binaries": ["google-chrome", "chromium"],
    },
    {
        "id": "firefox",
        "name": "Mozilla Firefox",
        "macos_apps": ["/Applications/Firefox.app"],
        "windows_paths": [
            r"%ProgramFiles%\Mozilla Firefox\firefox.exe",
            r"%ProgramFiles(x86)%\Mozilla Firefox\firefox.exe",
        ],
        "binaries": ["firefox"],
    },
]


def _expand_win_path(path_str: str) -> str:
    return os.path.expandvars(path_str)


def _check_port_open(host: str, port: int, timeout: float = 0.25) -> bool:
    sock: Optional[socket.socket] = None
    try:
        sock = socket.create_connection((host, port), timeout=timeout)
        return True
    except OSError:
        return False
    finally:
        if sock is not None:
            try:
                sock.close()
            except Exception:
                pass


def _list_running_process_lines() -> List[str]:
    """Read-only process list query."""
    try:
        if sys.platform == "win32":
            out = subprocess.check_output(
                ["tasklist", "/FO", "CSV", "/NH"],
                text=True,
                stderr=subprocess.DEVNULL,
                timeout=3.0,
            )
            return [line.strip().lower() for line in out.splitlines() if line.strip()]
        out = subprocess.check_output(
            ["ps", "-axo", "comm="],
            text=True,
            stderr=subprocess.DEVNULL,
            timeout=2.0,
        )
        return [line.strip().lower() for line in out.splitlines() if line.strip()]
    except Exception:
        return []


def _check_is_admin() -> bool:
    try:
        if sys.platform == "win32":
            return bool(ctypes.windll.shell32.IsUserAnAdmin())
        return os.geteuid() == 0  # type: ignore[attr-defined]
    except Exception:
        return False


def _detect_system_proxy_enabled(os_name: str) -> bool:
    """Best-effort read-only check whether an OS-level HTTP/HTTPS system proxy is enabled."""
    try:
        if os_name == "darwin":
            out = subprocess.check_output(
                ["scutil", "--proxy"],
                text=True,
                stderr=subprocess.DEVNULL,
                timeout=2.0,
            )
            return ("HTTPEnable : 1" in out) or ("HTTPSEnable : 1" in out) or ("SOCKSEnable : 1" in out)
        if os_name == "win32":
            out = subprocess.check_output(
                [
                    "powershell",
                    "-NoProfile",
                    "-Command",
                    "(Get-ItemProperty 'HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Internet Settings').ProxyEnable",
                ],
                text=True,
                stderr=subprocess.DEVNULL,
                timeout=2.5,
            ).strip()
            return out == "1"
    except Exception:
        pass
    return False


def _detect_tun_present(os_name: str) -> bool:
    """Best-effort read-only check for active TUN virtual interface."""
    try:
        if os_name == "darwin":
            out = subprocess.check_output(
                ["ifconfig"],
                text=True,
                stderr=subprocess.DEVNULL,
                timeout=2.0,
            )
            current = ""
            up = False
            for line in out.splitlines():
                if not line.startswith((" ", "\t")) and ":" in line:
                    current = line.split(":", 1)[0].strip().lower()
                    up = "UP" in line
                elif up and current.startswith(("utun", "tun", "wg")) and "inet " in line and "127.0.0.1" not in line:
                    return True
            return False
        if os_name == "win32":
            out = subprocess.check_output(
                [
                    "powershell",
                    "-NoProfile",
                    "-Command",
                    "(Get-NetAdapter -ErrorAction SilentlyContinue | Where-Object { $_.Status -eq 'Up' -and $_.Name -match 'Mihomo|Clash|Sing-box|Meta|WireGuard|Tailscale|Wintun' }).Name",
                ],
                text=True,
                stderr=subprocess.DEVNULL,
                timeout=3.0,
            ).strip()
            return bool(out)
    except Exception:
        pass
    return False


def detect_port_conflicts(
    port_checker: Optional[Callable[[str, int], bool]] = None,
    running_proxies: Optional[List[str]] = None,
    system_proxy_enabled: Optional[bool] = None,
    tun_active: Optional[bool] = None,
) -> Dict[str, Any]:
    """Detect occupied proxy ports, multi-proxy co-existence, and system-proxy + TUN overlap."""
    checker = port_checker or (lambda h, p: _check_port_open(h, p, 0.2))
    occupied: List[Dict[str, Any]] = []
    for port, label in COMMON_PROXY_PORTS:
        if checker("127.0.0.1", port):
            occupied.append({"port": port, "label": label})

    warnings: List[Dict[str, str]] = []
    running = running_proxies or []
    # Deduplicate Mihomo inside Clash Verge Rev (verge-mihomo is child of Clash Verge Rev).
    distinct_running = [p for p in running if not (p == "mihomo" and "clash-verge-rev" in running)]
    if len(distinct_running) >= 2:
        warnings.append(
            {
                "code": "multi_proxy_coexistence",
                "severity": "warn",
                "message": f"检测到多个代理客户端同时运行 ({', '.join(distinct_running)})，可能争夺 TUN 网卡或系统代理端口。",
                "fix": "建议只保留一个主力代理客户端开启 TUN 模式，其余客户端退出或关闭系统代理。",
            }
        )

    occ_ports = {item["port"] for item in occupied}
    if 7890 in occ_ports and 7897 in occ_ports:
        warnings.append(
            {
                "code": "clash_port_overlap",
                "severity": "warn",
                "message": "7890 与 7897 两个 Clash 常用端口同时被占用，请确认各自归属避免规则接错端口。",
                "fix": "在 config.json 中明确指定主力客户端的监听端口。",
            }
        )

    if system_proxy_enabled and tun_active:
        warnings.append(
            {
                "code": "system_proxy_and_tun_both_on",
                "severity": "info",
                "message": "同时开启了系统代理与 TUN 虚拟网卡模式。",
                "fix": "部分应用可能出现双层代理或回环；通常只需开启 TUN 模式，或按需保留系统代理但关闭多余接管。",
            }
        )

    return {
        "occupied_ports": occupied,
        "running_proxy_clients": distinct_running,
        "system_proxy_enabled": bool(system_proxy_enabled),
        "tun_active": bool(tun_active),
        "warnings": warnings,
    }


def _spec_installed(
    spec: Dict[str, Any],
    os_name: str,
    path_exists: Callable[[str], bool],
    which_fn: Callable[[str], Optional[str]],
) -> Optional[str]:
    if os_name == "darwin":
        for p in spec.get("macos_apps", []):
            if path_exists(p):
                return p
    elif os_name == "win32":
        for raw_p in spec.get("windows_paths", []):
            exp = _expand_win_path(raw_p)
            if path_exists(exp):
                return exp
    for b in spec.get("binaries", []):
        found = which_fn(b)
        if found:
            return found
    return None


def detect_environment(
    *,
    os_name: Optional[str] = None,
    machine: Optional[str] = None,
    path_exists: Optional[Callable[[str], bool]] = None,
    which_fn: Optional[Callable[[str], Optional[str]]] = None,
    port_checker: Optional[Callable[[str, int], bool]] = None,
    process_lines: Optional[List[str]] = None,
    system_proxy_enabled: Optional[bool] = None,
    tun_active: Optional[bool] = None,
    probe_host: bool = True,
) -> Dict[str, Any]:
    """
    Perform a comprehensive, read-only environment scan.
    Returns OS info, package managers, Python, proxy clients, firewalls, AI apps,
    missing recommended packages, and port/proxy conflict warnings.
    """
    eff_os = os_name or sys.platform
    eff_machine = machine or platform.machine()
    exists = path_exists or (lambda p: os.path.exists(p))
    which = which_fn or shutil.which

    # Package managers
    pkg_managers = {
        "brew": which("brew"),
        "winget": which("winget"),
        "choco": which("choco"),
        "scoop": which("scoop"),
        "apt": which("apt-get"),
        "git": which("git"),
        "curl": which("curl"),
    }

    # Python runtime
    python_info = {
        "version": platform.python_version(),
        "executable": sys.executable,
        "pythonw": which("pythonw") if eff_os == "win32" else None,
        "ok": sys.version_info >= (3, 8),
    }

    # Proxy clients
    procs = process_lines if process_lines is not None else (_list_running_process_lines() if probe_host else [])
    installed_proxies: List[Dict[str, Any]] = []
    running_proxy_ids: List[str] = []
    for spec in PROXY_CLIENT_SPECS:
        found_path = _spec_installed(spec, eff_os, exists, which)
        is_running = any(
            kw in line for kw in spec.get("process_keywords", []) for line in procs
        )
        if found_path or is_running:
            installed_proxies.append(
                {
                    "id": spec["id"],
                    "name": spec["name"],
                    "path": found_path or "",
                    "running": is_running,
                }
            )
        if is_running:
            running_proxy_ids.append(spec["id"])

    # Firewalls
    firewalls: List[Dict[str, Any]] = []
    if eff_os == "darwin":
        lulu_path = "/Applications/LuLu.app"
        firewalls.append(
            {
                "id": "lulu",
                "name": "LuLu 出站防火墙",
                "installed": exists(lulu_path),
                "path": lulu_path if exists(lulu_path) else "",
                "note": "推荐免费开源出站防火墙，拦截 AI 软件直连公网。",
            }
        )
    elif eff_os == "win32":
        firewalls.append(
            {
                "id": "windows-defender-firewall",
                "name": "Windows Defender 防火墙",
                "installed": True,
                "path": "NetFirewallRule",
                "note": "系统自带防火墙，需管理员权限 (UAC) 添加出站拦截规则。",
            }
        )
    else:
        firewalls.append(
            {
                "id": "linux-firewall",
                "name": "iptables / nftables / ufw",
                "installed": bool(which("nft") or which("iptables") or which("ufw")),
                "path": which("nft") or which("iptables") or which("ufw") or "",
                "note": "Linux 可按需配合系统防火墙限制直连出站。",
            }
        )

    # AI clients & browsers
    ai_clients: List[Dict[str, Any]] = []
    for spec in AI_CLIENT_SPECS:
        found_path = _spec_installed(spec, eff_os, exists, which)
        if found_path:
            ai_clients.append({"id": spec["id"], "name": spec["name"], "path": found_path})

    # Missing software recommendations
    missing_required: List[str] = []
    missing_recommended: List[str] = []
    if not python_info["ok"]:
        missing_required.append("python3")
    if not installed_proxies:
        missing_required.append("clash-verge-rev")
    if eff_os == "darwin" and not exists("/Applications/LuLu.app"):
        missing_recommended.append("lulu")

    # Conflicts & co-existence
    sys_proxy = (
        system_proxy_enabled
        if system_proxy_enabled is not None
        else (_detect_system_proxy_enabled(eff_os) if probe_host else False)
    )
    tun_on = tun_active if tun_active is not None else (_detect_tun_present(eff_os) if probe_host else False)
    conflicts = detect_port_conflicts(
        port_checker=(port_checker if port_checker is not None else ((lambda h, p: False) if not probe_host else None)),
        running_proxies=running_proxy_ids,
        system_proxy_enabled=sys_proxy,
        tun_active=tun_on,
    )

    permissions = build_permission_checklist(eff_os, is_admin=_check_is_admin() if probe_host else False)

    return {
        "os": {
            "platform": eff_os,
            "system": "macOS" if eff_os == "darwin" else ("Windows" if eff_os == "win32" else "Linux"),
            "release": platform.release(),
            "machine": eff_machine,
        },
        "python": python_info,
        "package_managers": pkg_managers,
        "installed_proxies": installed_proxies,
        "firewalls": firewalls,
        "ai_clients": ai_clients,
        "missing_required": missing_required,
        "missing_recommended": missing_recommended,
        "conflicts": conflicts,
        "permissions": permissions,
    }


def build_permission_checklist(os_name: str, is_admin: bool = False) -> Dict[str, Any]:
    """Generate clear OS-specific permission & security prompt guidance."""
    if os_name == "darwin":
        return {
            "os": "macOS",
            "is_admin": is_admin,
            "items": [
                {
                    "id": "sudo",
                    "title": "管理员密码授权 (sudo)",
                    "when": "开启 Clash TUN 虚拟网卡、配置系统 IPv6 仅本地链路或安装系统服务时",
                    "action": "输入开机密码（终端输入不显示星号属正常现象）并回车。",
                    "command_hint": "sudo networksetup -setv6linklocal \"Wi-Fi\"",
                },
                {
                    "id": "gatekeeper_xattr",
                    "title": "Gatekeeper 隔离属性提示（无法验证开发者 / 已损坏）",
                    "when": "通过镜像直接下载安装 Clash Verge Rev / LuLu 等 DMG 应用后首次打开",
                    "action": "移除 quarantine 属性，或在「系统设置 → 隐私与安全性」点击「仍要打开」。",
                    "command_hint": "xattr -dr com.apple.quarantine \"/Applications/Clash Verge.app\"",
                },
                {
                    "id": "system_extension",
                    "title": "系统扩展 / 网络过滤扩展（LuLu 与 Clash TUN）",
                    "when": "首次启用 LuLu 出站防火墙或 Clash Verge 服务模式/TUN",
                    "action": "在弹窗点「打开系统设置」，于「隐私与安全性 → 网络扩展/后台项目」开启允许并确认 VPN 配置弹窗。",
                    "command_hint": "",
                },
                {
                    "id": "launch_agent",
                    "title": "登录项与 LaunchAgent 后台守护权限",
                    "when": "安装 ~/Library/LaunchAgents/com.ai-ip-guard.watchdog.plist 后",
                    "action": "如右上角弹出「已添加后台项目」，请保持在「系统设置 → 通用 → 登录项」中允许运行。",
                    "command_hint": "launchctl list | grep com.ai-ip-guard.watchdog",
                },
            ],
        }
    if os_name == "win32":
        return {
            "os": "Windows",
            "is_admin": is_admin,
            "items": [
                {
                    "id": "uac",
                    "title": "UAC 用户账户控制提权",
                    "when": "添加 Windows Defender 防火墙出站拦截规则、安装 Clash TUN 服务或注册高权限计划任务时",
                    "action": "在弹出的管理员确认框中点击「是」，或右键 PowerShell 选择「以管理员身份运行」。",
                    "command_hint": "Start-Process powershell -Verb RunAs",
                },
                {
                    "id": "execution_policy",
                    "title": "PowerShell 脚本执行策略 (ExecutionPolicy)",
                    "when": "运行 .ps1 安装/防火墙脚本提示“禁止运行脚本”时",
                    "action": "使用单次放行参数 -ExecutionPolicy Bypass（不永久降低系统安全策略）。",
                    "command_hint": "powershell -ExecutionPolicy Bypass -File scripts\\install-windows.ps1",
                },
                {
                    "id": "defender_smartscreen",
                    "title": "Windows Defender / SmartScreen 误报提示",
                    "when": "下载开源代理安装包或运行含 NtSuspendProcess 逻辑的看门狗脚本时",
                    "action": "核对下载来源与 SHA256 后，在 SmartScreen 点击「更多信息 → 仍要运行」；如被误杀可仅对 ~/.config/ai-ip-guard 添加白名单。",
                    "command_hint": "",
                },
                {
                    "id": "scheduled_task",
                    "title": "计划任务后台静默守护",
                    "when": "注册 AI-IP-Guard-Watchdog 登录自启任务时",
                    "action": "通过 pythonw.exe 无黑框后台运行；可在「任务计划程序」查看运行状态。",
                    "command_hint": "Get-ScheduledTask -TaskName 'AI-IP-Guard-Watchdog'",
                },
            ],
        }
    return {
        "os": "Linux",
        "is_admin": is_admin,
        "items": [
            {
                "id": "sudo_net",
                "title": "sudo / CAP_NET_ADMIN 权限",
                "when": "启用 TUN 或防火墙规则时",
                "action": "按需使用 sudo 授权。",
                "command_hint": "",
            }
        ],
    }
