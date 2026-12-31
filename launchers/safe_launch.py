#!/usr/bin/env python3
"""
AI IP Guard — Fail-Closed Pre-Launch Gate (启动前门禁)

Verifies proxy health AND optional Cloudflare /cdn-cgi/trace exit country / IP
BEFORE starting any target AI CLI or application. If any check fails, refuses to
launch (exit code 69) so zero direct packets can ever be sent.

Usage:
  python3 launchers/safe_launch.py -- claude
  python3 launchers/safe_launch.py --proxy http://127.0.0.1:7890 --allowed-countries US,JP -- claude
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import urllib.request
from pathlib import Path
from typing import Dict, List, Optional, Tuple

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import ai_ip_guard as guard  # noqa: E402


def verify_cdn_trace(
    hosts: List[str],
    proxy_url: str = "",
    allowed_countries: Optional[List[str]] = None,
    expected_ip: str = "",
    timeout: float = 6.0,
) -> Tuple[bool, str]:
    """Check https://<host>/cdn-cgi/trace via proxy to verify exit loc and optional IP."""
    allowed = {c.upper() for c in (allowed_countries or []) if c}
    handlers = []
    if proxy_url:
        handlers.append(urllib.request.ProxyHandler({"http": proxy_url, "https": proxy_url}))
    opener = urllib.request.build_opener(*handlers)

    for host in hosts:
        url = f"https://{host}/cdn-cgi/trace"
        req = urllib.request.Request(url, headers={"User-Agent": f"ai-ip-guard/{guard.__version__}"})
        try:
            with opener.open(req, timeout=timeout) as resp:
                body = resp.read().decode("utf-8", errors="replace")
        except Exception as exc:
            return False, f"{host} 出口连通性检测失败: {exc}"

        kv: Dict[str, str] = {}
        for line in body.splitlines():
            if "=" in line:
                k, v = line.split("=", 1)
                kv[k.strip()] = v.strip()

        loc = kv.get("loc", "").upper()
        ip = kv.get("ip", "")
        if allowed and loc not in allowed:
            return False, f"{host} 当前出口国家为 {loc or '未知'}，不在允许列表 {sorted(allowed)} 中"
        if expected_ip and ip != expected_ip:
            return False, f"{host} 当前出口 IP 为 {ip or '未知'}，与指定专属 IP ({expected_ip}) 不一致"

    return True, "trace_ok"


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="safe-launch",
        description="Fail-closed pre-launch gate: refuses to start the target command if proxy/exit checks fail.",
    )
    parser.add_argument("-c", "--config", type=Path, default=guard.DEFAULT_CONFIG_PATH)
    parser.add_argument("--proxy", default="", help="Optional proxy URL to inject (e.g. http://127.0.0.1:7890)")
    parser.add_argument(
        "--trace-hosts",
        default="",
        help="Optional comma-separated hosts for /cdn-cgi/trace check (e.g. api.anthropic.com,claude.ai)",
    )
    parser.add_argument(
        "--allowed-countries",
        default="",
        help="Optional comma-separated ISO country codes allowed by trace check (e.g. US,JP,SG)",
    )
    parser.add_argument("--expected-ip", default="", help="Optional exact dedicated exit IP required")
    parser.add_argument(
        "--no-proxy-env",
        action="store_true",
        help="Strip HTTP_PROXY/HTTPS_PROXY/ALL_PROXY before launching (recommended when TUN + firewall enforce routing).",
    )
    parser.add_argument(
        "--disable-telemetry",
        action="store_true",
        help="Inject DO_NOT_TRACK=1 and Claude Code non-essential telemetry/OTEL disable env vars.",
    )
    parser.add_argument("command", nargs=argparse.REMAINDER, help="Command to run after '--'")
    args = parser.parse_args(argv)

    cmd = list(args.command)
    if cmd and cmd[0] == "--":
        cmd = cmd[1:]
    if not cmd:
        print("[ERROR] 请在 -- 后面提供要启动的命令，例如: python3 launchers/safe_launch.py -- claude", file=sys.stderr)
        return 2

    if not args.config.exists():
        print(f"[BLOCKED] 未找到配置文件 {args.config}，拒绝启动。", file=sys.stderr)
        return 69

    config = guard.load_config(args.config)
    logger = guard.GuardLogger(guard.DEFAULT_LOG_PATH, verbose=False)
    ctrl = guard.ProcessController(config.get("targets", {}), dry_run=True)
    engine = guard.IPGuardEngine(config=config, controller=ctrl, logger=logger)

    res = engine.run_checks()
    if res.status != "ok":
        print(
            f"[BLOCKED] 已阻止启动：代理健康检查未通过 (adapter={res.adapter}, status={res.status}, reason={res.reason})",
            file=sys.stderr,
        )
        return 69

    trace_hosts = [h.strip() for h in args.trace_hosts.split(",") if h.strip()]
    allowed_countries = [c.strip().upper() for c in args.allowed_countries.split(",") if c.strip()]
    if trace_hosts:
        ok, msg = verify_cdn_trace(
            hosts=trace_hosts,
            proxy_url=args.proxy,
            allowed_countries=allowed_countries,
            expected_ip=args.expected_ip.strip(),
        )
        if not ok:
            print(f"[BLOCKED] 已阻止启动：{msg}", file=sys.stderr)
            return 69

    env = os.environ.copy()
    if args.no_proxy_env:
        for k in ("http_proxy", "https_proxy", "HTTP_PROXY", "HTTPS_PROXY", "no_proxy", "NO_PROXY", "all_proxy", "ALL_PROXY"):
            env.pop(k, None)
    elif args.proxy:
        env["http_proxy"] = args.proxy
        env["https_proxy"] = args.proxy
        env["HTTP_PROXY"] = args.proxy
        env["HTTPS_PROXY"] = args.proxy
        for k in ("no_proxy", "NO_PROXY", "all_proxy", "ALL_PROXY"):
            env.pop(k, None)

    if args.disable_telemetry:
        env["CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC"] = "1"
        env["DISABLE_TELEMETRY"] = "1"
        env["DISABLE_ERROR_REPORTING"] = "1"
        env["DO_NOT_TRACK"] = "1"
        env["OTEL_METRICS_EXPORTER"] = "none"
        env["OTEL_LOGS_EXPORTER"] = "none"
        env["OTEL_TRACES_EXPORTER"] = "none"

    return subprocess.call(cmd, env=env)


if __name__ == "__main__":
    raise SystemExit(main())
