#!/usr/bin/env python3
"""
Interactive beginner-friendly setup wizard for AI IP Guard.
Guides non-technical users through generating ~/.config/ai-ip-guard/config.json
and runs an immediate self-check.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_CONFIG = Path.home() / ".config" / "ai-ip-guard" / "config.json"


def ask(prompt: str, default: str = "") -> str:
    suffix = f" [默认: {default}]" if default else ""
    try:
        val = input(f"{prompt}{suffix}: ").strip()
    except EOFError:
        val = ""
    return val or default


def ask_yes_no(prompt: str, default: bool = True) -> bool:
    hint = "Y/n" if default else "y/N"
    val = ask(f"{prompt} ({hint})", "y" if default else "n").lower()
    return val in ("y", "yes", "1", "true", "是")


def main() -> int:
    print("=" * 60)
    print("  AI IP Guard — 交互式配置向导（零代码 1 分钟搞定）")
    print("=" * 60)
    print("\n第 1 步：请选择你平时使用的代理/VPN 软件类型：")
    print("  1) Clash 系（Clash Verge / Clash Party / FlClash / Mihomo / Stash）")
    print("  2) 通用本地代理端口（v2rayN / V2Ray / Sing-box / Shadowsocks / Surge 等）")
    print("  3) 纯 VPN / TUN 虚拟网卡（WireGuard / Tailscale / OpenVPN / 系统 TUN）")

    mode = ask("请输入编号 (1/2/3)", "1")

    checks = {
        "clash_api": {
            "enabled": False,
            "unix_socket": "",
            "api_url": "http://127.0.0.1:9090",
            "secret": "",
            "timeout_seconds": 1.0,
            "required_mode": "rule",
            "require_tun": True,
            "proxy_group": "AI-Proxy",
            "forbidden_nodes": ["DIRECT", "REJECT"],
            "allowed_node_regex": "",
        },
        "proxy_port": {
            "enabled": False,
            "host": "127.0.0.1",
            "port": 7890,
            "timeout_seconds": 1.0,
        },
        "tun_interface": {
            "enabled": False,
            "interface_regex": "^(utun|tun|wg|Mihomo|Clash|Sing-box|Tailscale)",
            "timeout_seconds": 1.5,
        },
        "exit_ip": {
            "enabled": False,
            "url": "https://api.country.is",
            "proxy_url": "http://127.0.0.1:7890",
            "country_field": "country",
            "interval_seconds": 60,
            "timeout_seconds": 3.0,
            "allowed_countries": ["US", "JP", "SG"],
            "forbidden_countries": ["CN", "HK", "RU"],
        },
    }

    if mode == "1":
        checks["clash_api"]["enabled"] = True
        use_sock = False
        if sys.platform != "win32":
            use_sock = ask_yes_no("是否通过 Unix Socket 连接 Clash？（不确定请选 n，用端口更通用）", False)
        if use_sock:
            checks["clash_api"]["unix_socket"] = ask(
                "请输入 Clash Unix Socket 路径",
                "/var/run/clash-verge-service/verge-mihomo.sock",
            )
            checks["clash_api"]["api_url"] = ""
        else:
            checks["clash_api"]["api_url"] = ask("请输入 Clash 外部控制地址", "http://127.0.0.1:9090")
            checks["clash_api"]["secret"] = ask("请输入 Clash API 密钥 (Secret，没有请直接回车)", "")
        checks["clash_api"]["proxy_group"] = ask(
            "请输入你给 AI 专用的策略组名称（留空则只检查模式和 TUN）",
            "AI-Proxy",
        )
        checks["clash_api"]["require_tun"] = ask_yes_no("是否要求必须开启 TUN（虚拟网卡）模式？", True)
    elif mode == "2":
        checks["proxy_port"]["enabled"] = True
        checks["proxy_port"]["host"] = ask("本地代理地址", "127.0.0.1")
        checks["proxy_port"]["port"] = int(ask("本地代理端口（常见: Clash 7890, v2rayN 10808/10809, Surge 6152）", "7890"))
    else:
        checks["tun_interface"]["enabled"] = True
        checks["tun_interface"]["interface_regex"] = ask(
            "虚拟网卡名称匹配规则（默认已覆盖常见 VPN/TUN，直接回车即可）",
            "^(utun|tun|wg|Mihomo|Clash|Sing-box|Tailscale)",
        )

    print("\n第 2 步：可选增强 —— 定期校验出口国家（防止节点漂移或回落）")
    if ask_yes_no("是否开启出口国家定期校验？（每 60 秒检查一次）", False):
        checks["exit_ip"]["enabled"] = True
        if checks["proxy_port"]["enabled"]:
            default_proxy = f"http://{checks['proxy_port']['host']}:{checks['proxy_port']['port']}"
        else:
            default_proxy = "http://127.0.0.1:7890"
        checks["exit_ip"]["proxy_url"] = ask("校验请求走的本地代理地址（纯 TUN 模式可留空）", default_proxy)
        allowed_raw = ask("允许的国家代码（两位大写，逗号分隔，例如 US,JP,SG）", "US,JP,SG")
        checks["exit_ip"]["allowed_countries"] = [x.strip().upper() for x in allowed_raw.split(",") if x.strip()]

    print("\n第 3 步：选择要保护的程序")
    names_raw = ask(
        "要保护的进程名（逗号分隔，默认已覆盖 Claude 桌面端与命令行）",
        "Claude,Claude Helper,claude",
    )
    process_names = [x.strip() for x in names_raw.split(",") if x.strip()]
    browser_kw = ask(
        "专用浏览器配置文件关键词（可选，避免误杀你日常用的浏览器，留空跳过）",
        "AI-Dedicated",
    )
    cmdline_keywords = [x.strip() for x in browser_kw.split(",") if x.strip()]

    config = {
        "poll_interval_seconds": 0.25,
        "max_consecutive_timeouts": 3,
        "freeze_on_timeout": True,
        "log_path": str(DEFAULT_CONFIG.parent / "ai-ip-guard.log"),
        "targets": {
            "process_names": process_names,
            "cmdline_keywords": cmdline_keywords,
        },
        "checks": checks,
    }

    DEFAULT_CONFIG.parent.mkdir(parents=True, exist_ok=True)
    with DEFAULT_CONFIG.open("w", encoding="utf-8") as fh:
        json.dump(config, fh, indent=2, ensure_ascii=False)
        fh.write("\n")

    print(f"\n[OK] 配置文件已保存至: {DEFAULT_CONFIG}")
    print("\n第 4 步：正在运行单次体检测试 (--check-once)...")
    res = subprocess.run(
        [sys.executable, str(ROOT_DIR / "ai_ip_guard.py"), "-c", str(DEFAULT_CONFIG), "--check-once"],
        check=False,
    )
    if res.returncode == 0:
        print("\n[SUCCESS] 体检通过！接下来运行对应平台的安装脚本即可开机自动后台守护：")
        if sys.platform == "darwin":
            print("  bash scripts/install-macos.sh")
        elif sys.platform == "win32":
            print("  powershell -ExecutionPolicy Bypass -File scripts\\install-windows.ps1")
    else:
        print("\n[WARN] 体检未通过，请确认你的代理软件已启动且参数填写正确后重试。")
    return res.returncode


if __name__ == "__main__":
    raise SystemExit(main())
