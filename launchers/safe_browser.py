#!/usr/bin/env python3
"""
AI IP Guard — Fail-Closed Safe Browser Launcher (专用浏览器防漏启动器)

1. Checks proxy health via config.json BEFORE opening the browser.
2. Launches an isolated browser profile (default: AI-Dedicated) so your daily
   browser is never affected.
3. For Chromium browsers (Chrome / Edge / Brave), enforces:
   - --proxy-server=<proxy> & --proxy-bypass-list=<-loopback>
   - --force-webrtc-ip-handling-policy=disable_non_proxied_udp
   - --enforce-webrtc-ip-handling-policy
   so WebRTC UDP traffic can never leak your real local/public IP.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import List, Optional

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import ai_ip_guard as guard  # noqa: E402


def find_chromium_binary(custom_path: str = "") -> Optional[str]:
    if custom_path and Path(custom_path).exists():
        return custom_path
    if sys.platform == "darwin":
        candidates = [
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            "/Applications/Brave Browser.app/Contents/MacOS/Brave Browser",
            "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
        ]
    elif sys.platform == "win32":
        local_app = os.environ.get("LOCALAPPDATA", "")
        prog = os.environ.get("PROGRAMFILES", r"C:\Program Files")
        prog86 = os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)")
        candidates = [
            os.path.join(prog, "Google", "Chrome", "Application", "chrome.exe"),
            os.path.join(prog86, "Google", "Chrome", "Application", "chrome.exe"),
            os.path.join(local_app, "Google", "Chrome", "Application", "chrome.exe"),
            os.path.join(prog86, "Microsoft", "Edge", "Application", "msedge.exe"),
            os.path.join(prog, "BraveSoftware", "Brave-Browser", "Application", "brave.exe"),
        ]
    else:
        candidates = ["google-chrome", "chromium", "chromium-browser", "brave-browser", "microsoft-edge"]

    for item in candidates:
        if Path(item).exists():
            return item
        found = shutil.which(item)
        if found:
            return found
    return None


def main(argv: Optional[List[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        prog="safe-browser",
        description="Launch an isolated, WebRTC-locked, proxy-enforced browser only when proxy checks pass.",
    )
    parser.add_argument("-c", "--config", type=Path, default=guard.DEFAULT_CONFIG_PATH)
    parser.add_argument("--proxy", default="http://127.0.0.1:7890", help="Proxy URL (default: http://127.0.0.1:7890)")
    parser.add_argument("--profile", default="AI-Dedicated", help="Isolated profile name (default: AI-Dedicated)")
    parser.add_argument("--browser-bin", default="", help="Optional custom Chromium executable path")
    parser.add_argument("--url", default="https://claude.ai", help="Initial URL to open")
    args = parser.parse_args(argv)

    if not args.config.exists():
        print(f"[BLOCKED] 未找到配置文件 {args.config}，拒绝启动浏览器。", file=sys.stderr)
        return 69

    config = guard.load_config(args.config)
    logger = guard.GuardLogger(guard.DEFAULT_LOG_PATH, verbose=False)
    ctrl = guard.ProcessController(config.get("targets", {}), dry_run=True)
    engine = guard.IPGuardEngine(config=config, controller=ctrl, logger=logger)

    res = engine.run_checks()
    if res.status != "ok":
        print(
            f"[BLOCKED] 已阻止启动专用浏览器：代理未就绪 (adapter={res.adapter}, reason={res.reason})",
            file=sys.stderr,
        )
        return 69

    browser_bin = find_chromium_binary(args.browser_bin)
    if not browser_bin:
        print("[ERROR] 未找到 Chrome / Edge / Brave 浏览器，请用 --browser-bin 指定路径。", file=sys.stderr)
        return 1

    profile_dir = Path.home() / ".config" / "ai-ip-guard" / "browser-profiles" / args.profile
    profile_dir.mkdir(parents=True, exist_ok=True)

    launch_args = [
        browser_bin,
        f"--user-data-dir={profile_dir}",
        f"--proxy-server={args.proxy}",
        "--proxy-bypass-list=<-loopback>",
        "--force-webrtc-ip-handling-policy=disable_non_proxied_udp",
        "--enforce-webrtc-ip-handling-policy",
        args.url,
    ]
    subprocess.Popen(launch_args, start_new_session=True)
    print(f"[OK] 已安全启动隔离浏览器（配置目录: {profile_dir}，WebRTC 非代理 UDP 已禁用）。")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
