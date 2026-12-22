#!/usr/bin/env python3
"""
AI IP Guard — Cross-Platform Proxy Kill-Switch & Anti-False-Kill Watchdog
Supports macOS and Windows with zero third-party dependencies (Python 3.8+ stdlib).

Core mechanism:
- Definite proxy/route failure -> Instant kill (zero real-IP leak window).
- Health-check timeout (e.g. high CPU load) -> Immediately freeze/suspend target
  processes (SIGSTOP on macOS, NtSuspendProcess on Windows), unfreeze on recovery,
  or kill after N consecutive timeouts.
"""

from __future__ import annotations

import argparse
import ctypes
import http.client
import json
import os
import platform
import re
import signal
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

__version__ = "1.0.0"

IS_MACOS = sys.platform == "darwin"
IS_WINDOWS = sys.platform == "win32"
IS_LINUX = sys.platform.startswith("linux")

DEFAULT_CONFIG_PATH = Path.home() / ".config" / "ai-ip-guard" / "config.json"
DEFAULT_LOG_PATH = (
    Path(os.environ.get("TEMP", "/tmp")) / "ai-ip-guard.log"
    if IS_WINDOWS
    else Path("/tmp/ai-ip-guard.log")
)


@dataclass
class CheckResult:
    """Result of a single health-check adapter."""

    adapter: str
    status: str  # "ok", "timeout", "fail"
    reason: str
    code: str = "0"


@dataclass
class GuardState:
    """Mutable runtime state across polling iterations."""

    consecutive_timeouts: int = 0
    frozen_pids: set = field(default_factory=set)
    last_exit_ip_check: float = 0.0
    last_exit_ip_result: Optional[CheckResult] = None


# ---------------------------------------------------------------------------
# Logging & System Metrics
# ---------------------------------------------------------------------------


def get_system_load() -> str:
    """Return a short system load string without failing on any OS."""
    try:
        if hasattr(os, "getloadavg"):
            l1, l5, l15 = os.getloadavg()
            return f"{l1:.2f} {l5:.2f} {l15:.2f}"
    except OSError:
        pass
    if IS_WINDOWS:
        try:
            out = subprocess.check_output(
                [
                    "powershell",
                    "-NoProfile",
                    "-Command",
                    "(Get-CimInstance Win32_Processor | Measure-Object -Property LoadPercentage -Average).Average",
                ],
                timeout=1.5,
                stderr=subprocess.DEVNULL,
                text=True,
            ).strip()
            if out:
                return f"cpu={out}%"
        except Exception:
            pass
    return "unknown"


class GuardLogger:
    """Simple rotating file + optional stdout logger."""

    def __init__(
        self,
        log_path: Path,
        max_bytes: int = 5 * 1024 * 1024,
        verbose: bool = False,
    ) -> None:
        self.log_path = log_path
        self.max_bytes = max_bytes
        self.verbose = verbose

    def _rotate_if_needed(self) -> None:
        try:
            if self.log_path.exists() and self.log_path.stat().st_size > self.max_bytes:
                backup = self.log_path.with_suffix(self.log_path.suffix + ".1")
                if backup.exists():
                    backup.unlink()
                self.log_path.rename(backup)
        except OSError:
            pass

    def log(self, level: str, message: str) -> None:
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        line = f"{ts} [{level}] {message}"
        if self.verbose or level in ("ERROR", "KILL"):
            print(line, file=sys.stderr if level == "ERROR" else sys.stdout, flush=True)
        try:
            self.log_path.parent.mkdir(parents=True, exist_ok=True)
            self._rotate_if_needed()
            with self.log_path.open("a", encoding="utf-8") as fh:
                fh.write(line + "\n")
        except OSError:
            pass


# ---------------------------------------------------------------------------
# HTTP over Unix Domain Socket (stdlib only)
# ---------------------------------------------------------------------------


class UnixHTTPConnection(http.client.HTTPConnection):
    """HTTPConnection subclass that connects to a Unix domain socket."""

    def __init__(self, socket_path: str, timeout: float = 1.0) -> None:
        super().__init__("localhost", timeout=timeout)
        self.socket_path = socket_path

    def connect(self) -> None:
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.settimeout(self.timeout)
        sock.connect(self.socket_path)
        self.sock = sock


def http_get_json(
    url: Optional[str] = None,
    unix_socket: Optional[str] = None,
    path: str = "/",
    headers: Optional[Dict[str, str]] = None,
    timeout: float = 1.0,
) -> Tuple[str, Optional[Any], str]:
    """
    Fetch JSON via Unix socket or HTTP URL.
    Returns: (status, parsed_json, error_code_or_reason)
      status in {"ok", "timeout", "fail"}
    """
    req_headers = headers or {}
    if unix_socket:
        if not os.path.exists(unix_socket):
            return "fail", None, "socket_missing"
        conn: Optional[http.client.HTTPConnection] = None
        try:
            conn = UnixHTTPConnection(unix_socket, timeout=timeout)
            conn.request("GET", path, headers=req_headers)
            resp = conn.getresponse()
            raw = resp.read().decode("utf-8", errors="replace")
            if resp.status != 200:
                return "fail", None, f"http_{resp.status}"
            return "ok", json.loads(raw), "200"
        except (socket.timeout, TimeoutError):
            return "timeout", None, "timeout"
        except ConnectionRefusedError:
            return "fail", None, "connection_refused"
        except FileNotFoundError:
            return "fail", None, "socket_missing"
        except json.JSONDecodeError:
            return "fail", None, "invalid_json"
        except OSError as exc:
            return "fail", None, f"os_error:{exc.errno}"
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass

    if not url:
        return "fail", None, "missing_url"

    full_url = url.rstrip("/") + "/" + path.lstrip("/") if path != "/" else url
    req = urllib.request.Request(full_url, headers=req_headers, method="GET")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            if resp.status != 200:
                return "fail", None, f"http_{resp.status}"
            return "ok", json.loads(raw), "200"
    except urllib.error.HTTPError as exc:
        return "fail", None, f"http_{exc.code}"
    except urllib.error.URLError as exc:
        reason = exc.reason
        if isinstance(reason, (socket.timeout, TimeoutError)) or "timed out" in str(reason).lower():
            return "timeout", None, "timeout"
        if isinstance(reason, ConnectionRefusedError):
            return "fail", None, "connection_refused"
        return "fail", None, f"url_error:{reason}"
    except (socket.timeout, TimeoutError):
        return "timeout", None, "timeout"
    except json.JSONDecodeError:
        return "fail", None, "invalid_json"
    except Exception as exc:
        return "fail", None, f"error:{type(exc).__name__}"


# ---------------------------------------------------------------------------
# Health-Check Adapters (Proxy-Agnostic)
# ---------------------------------------------------------------------------


def check_clash_api(cfg: Dict[str, Any]) -> CheckResult:
    """
    Check Clash / Mihomo / Clash Verge / FlClash / Stash controller API.
    Supports Unix socket (macOS/Linux) or HTTP URL + optional Bearer secret.
    """
    unix_socket = cfg.get("unix_socket") or None
    api_url = cfg.get("api_url") or None
    secret = cfg.get("secret") or ""
    timeout = float(cfg.get("timeout_seconds", 1.0))
    required_mode = cfg.get("required_mode", "rule")
    require_tun = bool(cfg.get("require_tun", False))
    proxy_group = cfg.get("proxy_group") or ""
    forbidden_nodes = set(cfg.get("forbidden_nodes", ["DIRECT", "REJECT"]))
    allowed_node_regex = cfg.get("allowed_node_regex") or ""

    headers = {"Authorization": f"Bearer {secret}"} if secret else {}

    # 1. Check /configs
    status, data, code = http_get_json(
        url=api_url,
        unix_socket=unix_socket,
        path="/configs",
        headers=headers,
        timeout=timeout,
    )
    if status != "ok":
        return CheckResult("clash_api", status, f"configs_{code}", code)
    if not isinstance(data, dict):
        return CheckResult("clash_api", "fail", "configs_not_dict", "invalid_payload")

    if required_mode:
        mode = str(data.get("mode", "")).lower()
        if mode != str(required_mode).lower():
            return CheckResult("clash_api", "fail", f"mode_mismatch:{mode or 'empty'}", "mode_mismatch")

    if require_tun:
        tun_obj = data.get("tun")
        tun_enabled = isinstance(tun_obj, dict) and tun_obj.get("enable") is True
        if not tun_enabled:
            return CheckResult("clash_api", "fail", "tun_disabled", "tun_disabled")

    # 2. Check /proxies/<group> if configured
    if proxy_group:
        encoded_group = urllib.request.quote(proxy_group, safe="")
        status, pdata, code = http_get_json(
            url=api_url,
            unix_socket=unix_socket,
            path=f"/proxies/{encoded_group}",
            headers=headers,
            timeout=timeout,
        )
        if status != "ok":
            return CheckResult("clash_api", status, f"proxy_group_{code}", code)
        if not isinstance(pdata, dict):
            return CheckResult("clash_api", "fail", "proxy_group_not_dict", "invalid_payload")

        now_node = str(pdata.get("now", "")).strip()
        if not now_node:
            return CheckResult("clash_api", "fail", "proxy_now_empty", "empty_node")
        if now_node in forbidden_nodes:
            return CheckResult("clash_api", "fail", f"forbidden_node:{now_node}", "forbidden_node")
        if allowed_node_regex and not re.search(allowed_node_regex, now_node):
            return CheckResult("clash_api", "fail", f"node_not_allowed:{now_node}", "node_not_allowed")

    return CheckResult("clash_api", "ok", "healthy", "200")


def close_clash_connections(cfg: Dict[str, Any]) -> bool:
    """Best-effort DELETE /connections on Clash/Mihomo API to sever lingering sockets."""
    if not cfg.get("enabled") or not cfg.get("close_connections_on_kill", True):
        return False
    unix_socket = cfg.get("unix_socket") or None
    api_url = cfg.get("api_url") or None
    secret = cfg.get("secret") or ""
    timeout = min(1.0, float(cfg.get("timeout_seconds", 1.0)))
    headers = {"Authorization": f"Bearer {secret}"} if secret else {}

    if unix_socket:
        if not os.path.exists(unix_socket):
            return False
        conn: Optional[http.client.HTTPConnection] = None
        try:
            conn = UnixHTTPConnection(unix_socket, timeout=timeout)
            conn.request("DELETE", "/connections", headers=headers)
            resp = conn.getresponse()
            resp.read()
            return 200 <= resp.status < 300
        except Exception:
            return False
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass

    if not api_url:
        return False
    req = urllib.request.Request(
        api_url.rstrip("/") + "/connections",
        headers=headers,
        method="DELETE",
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return 200 <= resp.status < 300
    except Exception:
        return False


def check_proxy_port(cfg: Dict[str, Any]) -> CheckResult:
    """
    Universal check for ANY local HTTP/SOCKS5 proxy port
    (V2Ray, Xray, Sing-box, Shadowsocks, Surge, Clash, Nekoray, v2rayN, etc.).
    """
    host = str(cfg.get("host", "127.0.0.1"))
    port = int(cfg.get("port", 7890))
    timeout = float(cfg.get("timeout_seconds", 1.0))

    sock: Optional[socket.socket] = None
    try:
        sock = socket.create_connection((host, port), timeout=timeout)
        return CheckResult("proxy_port", "ok", f"{host}:{port}_open", "0")
    except (socket.timeout, TimeoutError):
        return CheckResult("proxy_port", "timeout", f"{host}:{port}_timeout", "timeout")
    except ConnectionRefusedError:
        return CheckResult("proxy_port", "fail", f"{host}:{port}_refused", "connection_refused")
    except OSError as exc:
        return CheckResult("proxy_port", "fail", f"{host}:{port}_error:{exc.errno}", f"os_error:{exc.errno}")
    finally:
        if sock is not None:
            try:
                sock.close()
            except Exception:
                pass


def check_tun_interface(cfg: Dict[str, Any]) -> CheckResult:
    """
    Universal check for an active TUN/VPN network interface
    (WireGuard, Tailscale, OpenVPN, Sing-box TUN, Clash TUN, Surge Enhanced Mode).
    """
    pattern = str(cfg.get("interface_regex", r"^(utun|tun|wg|Mihomo|Clash|Sing-box|Tailscale)"))
    timeout = float(cfg.get("timeout_seconds", 1.5))

    try:
        if IS_MACOS or IS_LINUX:
            out = subprocess.check_output(["ifconfig"], timeout=timeout, text=True, stderr=subprocess.DEVNULL)
            # Look for a matching interface that has both UP and an inet address
            current_if = ""
            has_up = False
            for line in out.splitlines():
                if not line.startswith((" ", "\t")) and ":" in line:
                    current_if = line.split(":", 1)[0].strip()
                    has_up = "UP" in line
                elif current_if and has_up and re.search(pattern, current_if, re.IGNORECASE):
                    if "inet " in line and "127.0.0.1" not in line:
                        return CheckResult("tun_interface", "ok", f"active:{current_if}", "0")
            return CheckResult("tun_interface", "fail", "no_matching_active_tun", "tun_missing")
        if IS_WINDOWS:
            ps_cmd = (
                "Get-NetAdapter | Where-Object { $_.Status -eq 'Up' } | "
                "Select-Object -ExpandProperty Name"
            )
            out = subprocess.check_output(
                ["powershell", "-NoProfile", "-Command", ps_cmd],
                timeout=timeout + 1.0,
                text=True,
                stderr=subprocess.DEVNULL,
            )
            for name in out.splitlines():
                name = name.strip()
                if name and re.search(pattern, name, re.IGNORECASE):
                    return CheckResult("tun_interface", "ok", f"active:{name}", "0")
            return CheckResult("tun_interface", "fail", "no_matching_active_tun", "tun_missing")
    except subprocess.TimeoutExpired:
        return CheckResult("tun_interface", "timeout", "interface_check_timeout", "timeout")
    except Exception as exc:
        return CheckResult("tun_interface", "fail", f"interface_check_error:{type(exc).__name__}", "error")

    return CheckResult("tun_interface", "fail", "unsupported_os", "unsupported")


def check_exit_ip(cfg: Dict[str, Any]) -> CheckResult:
    """
    Verify current exit country via proxy (or system TUN) against allowed/forbidden lists.
    Never hardcodes any country — users configure their own allowed/forbidden ISO codes.
    """
    url = str(cfg.get("url", "https://api.country.is"))
    proxy_url = cfg.get("proxy_url") or ""
    timeout = float(cfg.get("timeout_seconds", 3.0))
    country_field = str(cfg.get("country_field", "country"))
    allowed = {c.upper() for c in cfg.get("allowed_countries", []) if c}
    forbidden = {c.upper() for c in cfg.get("forbidden_countries", []) if c}

    handlers = []
    if proxy_url:
        handlers.append(urllib.request.ProxyHandler({"http": proxy_url, "https": proxy_url}))
    opener = urllib.request.build_opener(*handlers)
    req = urllib.request.Request(url, headers={"User-Agent": f"ai-ip-guard/{__version__}"})

    try:
        with opener.open(req, timeout=timeout) as resp:
            if resp.status != 200:
                return CheckResult("exit_ip", "fail", f"http_{resp.status}", f"http_{resp.status}")
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
    except urllib.error.URLError as exc:
        if isinstance(exc.reason, (socket.timeout, TimeoutError)) or "timed out" in str(exc.reason).lower():
            return CheckResult("exit_ip", "timeout", "exit_ip_timeout", "timeout")
        return CheckResult("exit_ip", "fail", f"exit_ip_url_error:{exc.reason}", "url_error")
    except (socket.timeout, TimeoutError):
        return CheckResult("exit_ip", "timeout", "exit_ip_timeout", "timeout")
    except json.JSONDecodeError:
        return CheckResult("exit_ip", "fail", "exit_ip_invalid_json", "invalid_json")
    except Exception as exc:
        return CheckResult("exit_ip", "fail", f"exit_ip_error:{type(exc).__name__}", "error")

    country = str(data.get(country_field, "")).strip().upper()
    if not country:
        return CheckResult("exit_ip", "fail", "exit_ip_missing_country", "missing_country")
    if forbidden and country in forbidden:
        return CheckResult("exit_ip", "fail", f"forbidden_country:{country}", "forbidden_country")
    if allowed and country not in allowed:
        return CheckResult("exit_ip", "fail", f"country_not_allowed:{country}", "country_not_allowed")

    return CheckResult("exit_ip", "ok", f"country:{country}", "200")


# ---------------------------------------------------------------------------
# Cross-Platform Process Discovery & Control (Suspend / Resume / Kill)
# ---------------------------------------------------------------------------


def _win_process_signal(pid: int, action: str) -> bool:
    """Suspend, resume, or terminate a process on Windows via Win32 API."""
    if not IS_WINDOWS:
        return False
    PROCESS_SUSPEND_RESUME = 0x0800
    PROCESS_TERMINATE = 0x0001
    kernel32 = ctypes.windll.kernel32
    ntdll = ctypes.windll.ntdll

    access = PROCESS_TERMINATE if action == "kill" else PROCESS_SUSPEND_RESUME
    handle = kernel32.OpenProcess(access, False, int(pid))
    if not handle:
        return False
    try:
        if action == "freeze":
            return ntdll.NtSuspendProcess(handle) == 0
        if action == "unfreeze":
            return ntdll.NtResumeProcess(handle) == 0
        if action == "kill":
            return bool(kernel32.TerminateProcess(handle, 1))
        return False
    finally:
        kernel32.CloseHandle(handle)


class ProcessController:
    """Finds and controls protected target processes on macOS, Linux, and Windows."""

    def __init__(self, targets_cfg: Dict[str, Any], dry_run: bool = False) -> None:
        self.process_names: List[str] = [str(x) for x in targets_cfg.get("process_names", []) if x]
        self.cmdline_keywords: List[str] = [str(x) for x in targets_cfg.get("cmdline_keywords", []) if x]
        self.dry_run = dry_run
        self._self_pid = os.getpid()

    def list_matching_pids(self) -> List[int]:
        """Return PIDs (including child PIDs) matching configured process names or cmdline keywords."""
        if IS_WINDOWS:
            return self._list_matching_pids_windows()
        return self._list_matching_pids_posix()

    def _list_matching_pids_posix(self) -> List[int]:
        try:
            out = subprocess.check_output(
                ["ps", "-axo", "pid=,ppid=,comm=,args="],
                text=True,
                stderr=subprocess.DEVNULL,
                timeout=2.0,
            )
        except Exception:
            return []

        matched = set()
        children_by_ppid: Dict[int, List[int]] = {}
        lower_names = {n.lower() for n in self.process_names}

        for line in out.splitlines():
            parts = line.strip().split(None, 3)
            if len(parts) < 3:
                continue
            try:
                pid = int(parts[0])
                ppid = int(parts[1])
            except ValueError:
                continue
            if pid == self._self_pid:
                continue
            comm = parts[2]
            args = parts[3] if len(parts) > 3 else comm
            children_by_ppid.setdefault(ppid, []).append(pid)

            base_comm = os.path.basename(comm).lower()
            if base_comm in lower_names:
                matched.add(pid)
                continue
            for kw in self.cmdline_keywords:
                if kw in args:
                    matched.add(pid)
                    break

        # Include descendants of matched parent processes (e.g. browser helper/content processes)
        queue = list(matched)
        while queue:
            cur = queue.pop()
            for child in children_by_ppid.get(cur, []):
                if child not in matched and child != self._self_pid:
                    matched.add(child)
                    queue.append(child)

        return sorted(matched)

    def _list_matching_pids_windows(self) -> List[int]:
        ps_cmd = (
            "Get-CimInstance Win32_Process | "
            "Select-Object ProcessId,ParentProcessId,Name,CommandLine | ConvertTo-Json -Compress"
        )
        try:
            out = subprocess.check_output(
                ["powershell", "-NoProfile", "-Command", ps_cmd],
                text=True,
                stderr=subprocess.DEVNULL,
                timeout=3.0,
            ).strip()
            if not out:
                return []
            rows = json.loads(out)
            if isinstance(rows, dict):
                rows = [rows]
        except Exception:
            return []

        matched = set()
        children_by_ppid: Dict[int, List[int]] = {}
        lower_names = {n.lower().removesuffix(".exe") for n in self.process_names}

        for row in rows:
            pid = int(row.get("ProcessId", 0))
            ppid = int(row.get("ParentProcessId", 0))
            if pid <= 0 or pid == self._self_pid:
                continue
            name = str(row.get("Name") or "").lower().removesuffix(".exe")
            cmdline = str(row.get("CommandLine") or "")
            children_by_ppid.setdefault(ppid, []).append(pid)

            if name in lower_names:
                matched.add(pid)
                continue
            for kw in self.cmdline_keywords:
                if kw in cmdline:
                    matched.add(pid)
                    break

        queue = list(matched)
        while queue:
            cur = queue.pop()
            for child in children_by_ppid.get(cur, []):
                if child not in matched and child != self._self_pid:
                    matched.add(child)
                    queue.append(child)

        return sorted(matched)

    def freeze(self, pids: Sequence[int]) -> List[int]:
        acted: List[int] = []
        for pid in pids:
            if self.dry_run:
                acted.append(pid)
                continue
            if IS_WINDOWS:
                if _win_process_signal(pid, "freeze"):
                    acted.append(pid)
            else:
                try:
                    os.kill(pid, signal.SIGSTOP)
                    acted.append(pid)
                except OSError:
                    pass
        return acted

    def unfreeze(self, pids: Sequence[int]) -> List[int]:
        acted: List[int] = []
        for pid in pids:
            if self.dry_run:
                acted.append(pid)
                continue
            if IS_WINDOWS:
                if _win_process_signal(pid, "unfreeze"):
                    acted.append(pid)
            else:
                try:
                    os.kill(pid, signal.SIGCONT)
                    acted.append(pid)
                except OSError:
                    pass
        return acted

    def kill(self, pids: Sequence[int]) -> List[int]:
        acted: List[int] = []
        for pid in pids:
            if self.dry_run:
                acted.append(pid)
                continue
            if IS_WINDOWS:
                if _win_process_signal(pid, "kill"):
                    acted.append(pid)
            else:
                try:
                    os.kill(pid, signal.SIGKILL)
                    acted.append(pid)
                except OSError:
                    pass
        return acted


# ---------------------------------------------------------------------------
# Core Watchdog Engine
# ---------------------------------------------------------------------------


class IPGuardEngine:
    """Runs configured health checks and applies the freeze/unfreeze/kill state machine."""

    def __init__(
        self,
        config: Dict[str, Any],
        controller: ProcessController,
        logger: GuardLogger,
        check_runners: Optional[Dict[str, Callable[[Dict[str, Any]], CheckResult]]] = None,
    ) -> None:
        self.config = config
        self.controller = controller
        self.logger = logger
        self.state = GuardState()
        self.check_runners = check_runners or {
            "clash_api": check_clash_api,
            "proxy_port": check_proxy_port,
            "tun_interface": check_tun_interface,
            "exit_ip": check_exit_ip,
        }

    @property
    def max_timeouts(self) -> int:
        return max(1, int(self.config.get("max_consecutive_timeouts", 3)))

    @property
    def freeze_on_timeout(self) -> bool:
        return bool(self.config.get("freeze_on_timeout", True))

    def run_checks(self, now: Optional[float] = None) -> CheckResult:
        """
        Execute all enabled checks in order.
        Returns the first failing or timing-out CheckResult, or an overall 'ok' CheckResult.
        """
        now_ts = time.monotonic() if now is None else now
        checks_cfg = self.config.get("checks", {})
        first_timeout: Optional[CheckResult] = None

        for name in ("clash_api", "proxy_port", "tun_interface", "exit_ip"):
            adapter_cfg = checks_cfg.get(name)
            if not isinstance(adapter_cfg, dict) or not adapter_cfg.get("enabled", False):
                continue

            if name == "exit_ip":
                interval = float(adapter_cfg.get("interval_seconds", 60.0))
                if (
                    self.state.last_exit_ip_result is not None
                    and (now_ts - self.state.last_exit_ip_check) < interval
                    and self.state.last_exit_ip_result.status == "ok"
                ):
                    continue

            runner = self.check_runners[name]
            result = runner(adapter_cfg)

            if name == "exit_ip":
                self.state.last_exit_ip_check = now_ts
                self.state.last_exit_ip_result = result

            if result.status == "fail":
                return result
            if result.status == "timeout" and first_timeout is None:
                first_timeout = result

        if first_timeout is not None:
            return first_timeout
        return CheckResult("all", "ok", "all_checks_passed", "0")

    def step(self, now: Optional[float] = None) -> str:
        """
        Execute one watchdog cycle.
        Returns action string: 'idle', 'ok', 'unfrozen', 'frozen', 'timeout_warn', 'killed'.
        """
        pids = self.controller.list_matching_pids()
        if not pids:
            # No protected app running; reset transient state.
            self.state.consecutive_timeouts = 0
            self.state.frozen_pids.clear()
            return "idle"

        result = self.run_checks(now=now)

        if result.status == "ok":
            if self.state.consecutive_timeouts > 0 or self.state.frozen_pids:
                to_unfreeze = sorted(set(pids) | self.state.frozen_pids)
                if self.freeze_on_timeout and to_unfreeze:
                    self.controller.unfreeze(to_unfreeze)
                self.logger.log(
                    "RECOVER",
                    f"adapter={result.adapter} recovered after {self.state.consecutive_timeouts} timeout(s); "
                    f"unfroze {len(to_unfreeze)} pid(s); load={get_system_load()}",
                )
                self.state.consecutive_timeouts = 0
                self.state.frozen_pids.clear()
                return "unfrozen"
            return "ok"

        if result.status == "timeout":
            self.state.consecutive_timeouts += 1
            count = self.state.consecutive_timeouts
            if count < self.max_timeouts:
                if self.freeze_on_timeout:
                    frozen = self.controller.freeze(pids)
                    self.state.frozen_pids.update(frozen)
                    self.logger.log(
                        "FREEZE",
                        f"adapter={result.adapter} reason={result.reason} code={result.code} "
                        f"timeouts={count}/{self.max_timeouts} frozen_pids={len(frozen)} "
                        f"dry_run={self.controller.dry_run} load={get_system_load()}",
                    )
                    return "frozen"
                self.logger.log(
                    "WARN",
                    f"adapter={result.adapter} reason={result.reason} code={result.code} "
                    f"timeouts={count}/{self.max_timeouts} load={get_system_load()}",
                )
                return "timeout_warn"

            # Reached max consecutive timeouts -> Kill
            to_kill = sorted(set(pids) | self.state.frozen_pids)
            self.controller.kill(to_kill)
            closed_conns = (
                False
                if self.controller.dry_run
                else close_clash_connections(self.config.get("checks", {}).get("clash_api", {}))
            )
            self.logger.log(
                "KILL",
                f"adapter={result.adapter} reason=timeout_limit_reached({result.reason}) code={result.code} "
                f"timeouts={count}/{self.max_timeouts} killed_pids={len(to_kill)} "
                f"closed_conns={closed_conns} dry_run={self.controller.dry_run} load={get_system_load()}",
            )
            self.state.consecutive_timeouts = 0
            self.state.frozen_pids.clear()
            return "killed"

        # Definite failure -> Instant Kill
        to_kill = sorted(set(pids) | self.state.frozen_pids)
        self.controller.kill(to_kill)
        closed_conns = (
            False
            if self.controller.dry_run
            else close_clash_connections(self.config.get("checks", {}).get("clash_api", {}))
        )
        self.logger.log(
            "KILL",
            f"adapter={result.adapter} reason={result.reason} code={result.code} "
            f"timeouts={self.state.consecutive_timeouts}/{self.max_timeouts} killed_pids={len(to_kill)} "
            f"closed_conns={closed_conns} dry_run={self.controller.dry_run} load={get_system_load()}",
        )
        self.state.consecutive_timeouts = 0
        self.state.frozen_pids.clear()
        return "killed"


# ---------------------------------------------------------------------------
# CLI Entrypoint
# ---------------------------------------------------------------------------


def load_config(path: Path) -> Dict[str, Any]:
    with path.open("r", encoding="utf-8") as fh:
        cfg = json.load(fh)
    if not isinstance(cfg, dict):
        raise ValueError("Config file must contain a JSON object")
    checks = cfg.get("checks", {})
    if not any(isinstance(v, dict) and v.get("enabled") for v in checks.values()):
        raise ValueError("At least one health check adapter must have 'enabled': true")
    return cfg


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="ai-ip-guard",
        description="Cross-platform AI IP leak protection watchdog (freeze on timeout, instant kill on leak).",
    )
    parser.add_argument(
        "-c",
        "--config",
        type=Path,
        default=DEFAULT_CONFIG_PATH,
        help=f"Path to config JSON (default: {DEFAULT_CONFIG_PATH})",
    )
    parser.add_argument(
        "--check-once",
        action="store_true",
        help="Run health checks once, print human-readable status, and exit (0=ok, 1=fail/timeout).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Log actions without actually freezing or killing any process.",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Also print log entries to stdout.",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"%(prog)s {__version__}",
    )
    args = parser.parse_args(argv)

    if not args.config.exists():
        print(
            f"[ERROR] Config file not found: {args.config}\n"
            f"Run 'python3 scripts/setup_wizard.py' to generate one, or copy config.example.json.",
            file=sys.stderr,
        )
        return 2

    try:
        config = load_config(args.config)
    except Exception as exc:
        print(f"[ERROR] Invalid config ({args.config}): {exc}", file=sys.stderr)
        return 2

    log_path = Path(os.path.expanduser(str(config.get("log_path", DEFAULT_LOG_PATH))))
    logger = GuardLogger(log_path=log_path, verbose=args.verbose or args.check_once)
    controller = ProcessController(config.get("targets", {}), dry_run=args.dry_run)
    engine = IPGuardEngine(config=config, controller=controller, logger=logger)

    if args.check_once:
        res = engine.run_checks()
        pids = controller.list_matching_pids()
        print(f"OS           : {platform.system()} {platform.release()}")
        print(f"Check Status : {res.status.upper()} (adapter={res.adapter}, reason={res.reason})")
        print(f"Matched PIDs : {pids if pids else 'none currently running'}")
        return 0 if res.status == "ok" else 1

    poll_interval = max(0.1, float(config.get("poll_interval_seconds", 0.25)))
    logger.log(
        "INFO",
        f"ai-ip-guard v{__version__} started (os={platform.system()}, poll={poll_interval}s, "
        f"max_timeouts={engine.max_timeouts}, freeze={engine.freeze_on_timeout}, dry_run={args.dry_run})",
    )

    try:
        while True:
            engine.step()
            time.sleep(poll_interval)
    except KeyboardInterrupt:
        # Safety: unfreeze any paused processes if user stops the daemon manually
        if engine.state.frozen_pids:
            controller.unfreeze(sorted(engine.state.frozen_pids))
        logger.log("INFO", "ai-ip-guard stopped by user")
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
