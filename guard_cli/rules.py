"""
Anti-leak rule & multi-client config generator.
Covers Claude / Chrome / Firefox / Cursor process-level locking, WebRTC/STUN blocking,
QUIC UDP 443 blocking, DNS leak protection, IPv6 hardening, and IP-echo consistency.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

AI_DOMAINS: List[str] = [
    "claude.ai",
    "anthropic.com",
    "claude.com",
    "claudeusercontent.com",
    "anthropic.statuspage.io",
    # Auth / Payment / KYC / Human verification domains to keep exit IP identical
    "accounts.google.com",
    "oauth2.googleapis.com",
    "withpersona.com",
    "stripe.com",
    "stripe.network",
    "challenges.cloudflare.com",
    "arkoselabs.com",
]

AI_DOMAIN_KEYWORDS: List[str] = ["anthropic", "claude"]

STUN_PORTS: List[int] = [3478, 5349, 19302, 19305, 19307]

DEFAULT_PROCESS_MAP: Dict[str, List[str]] = {
    "claude": ["Claude", "Claude Helper", "Claude.exe", "claude"],
    "cursor": ["Cursor", "Cursor Helper", "Cursor.exe", "cursor"],
    "chrome": ["Google Chrome", "chrome.exe"],
    "firefox": ["firefox", "Firefox", "firefox.exe"],
}


def build_watchdog_config(
    *,
    state_dir: Path,
    proxy_mode: str = "clash_api",
    api_url: str = "http://127.0.0.1:9097",
    unix_socket: str = "",
    proxy_port: int = 7897,
    proxy_group: str = "AI-Guard",
    selected_node: str = "",
    allowed_countries: Optional[Sequence[str]] = None,
    forbidden_countries: Optional[Sequence[str]] = None,
    clients: Optional[Sequence[str]] = None,
    require_tun: bool = True,
    enable_exit_ip: bool = True,
    browser_profile_keyword: str = "AI-Dedicated",
) -> Dict[str, Any]:
    """Build a complete ai-ip-guard watchdog config.json dict (zero secrets)."""
    selected_clients = [c.lower() for c in (clients or ["claude", "cursor"])]
    process_names: List[str] = []
    for cid in selected_clients:
        if cid in ("chrome", "firefox"):
            # Avoid killing user's daily browser; isolate by cmdline_keywords instead.
            continue
        for pname in DEFAULT_PROCESS_MAP.get(cid, []):
            if pname not in process_names:
                process_names.append(pname)
    if not process_names:
        process_names = ["Claude", "Claude Helper", "claude"]

    allowed_list = [c.upper() for c in (allowed_countries or ["KR", "JP", "US", "SG"])]
    forbidden_list = [c.upper() for c in (forbidden_countries or ["CN", "HK", "MO", "RU", "BY"])]

    allowed_node_regex = f"^{re.escape(selected_node)}$" if selected_node else ""
    proxy_url = f"http://127.0.0.1:{proxy_port}"

    return {
        "poll_interval_seconds": 0.25,
        "max_consecutive_timeouts": 3,
        "freeze_on_timeout": True,
        "log_path": str(state_dir / "ai-ip-guard.log"),
        "targets": {
            "process_names": process_names,
            "cmdline_keywords": [browser_profile_keyword] if browser_profile_keyword else [],
        },
        "checks": {
            "clash_api": {
                "enabled": proxy_mode == "clash_api",
                "unix_socket": unix_socket,
                "api_url": "" if unix_socket else api_url,
                "secret": "",
                "timeout_seconds": 1.0,
                "required_mode": "rule",
                "require_tun": bool(require_tun),
                "proxy_group": proxy_group,
                "close_connections_on_kill": True,
                "forbidden_nodes": ["DIRECT", "REJECT", "REJECT-DROP"],
                "allowed_node_regex": allowed_node_regex,
            },
            "proxy_port": {
                "enabled": proxy_mode == "proxy_port",
                "host": "127.0.0.1",
                "port": int(proxy_port),
                "timeout_seconds": 1.0,
            },
            "tun_interface": {
                "enabled": proxy_mode == "tun_interface",
                "interface_regex": "^(utun|tun|wg|Mihomo|Clash|Sing-box|Tailscale)",
                "timeout_seconds": 1.5,
            },
            "exit_ip": {
                "enabled": bool(enable_exit_ip),
                "url": "https://api.country.is",
                "secondary_url": "https://www.cloudflare.com/cdn-cgi/trace",
                "proxy_url": proxy_url if proxy_mode != "tun_interface" else "",
                "country_field": "country",
                "interval_seconds": 60,
                "timeout_seconds": 3.0,
                "allowed_countries": allowed_list,
                "forbidden_countries": forbidden_list,
            },
        },
    }


def generate_clash_rules(
    *,
    proxy_group: str = "AI-Guard",
    clients: Optional[Sequence[str]] = None,
) -> List[str]:
    """Generate ordered Clash/Mihomo fail-closed rules (QUIC + STUN + AI/OAuth/KYC + process locks)."""
    selected_clients = [c.lower() for c in (clients or ["claude", "cursor", "chrome", "firefox"])]
    rules: List[str] = []

    # 1. Block QUIC (UDP/443) for AI domains so traffic falls back cleanly to TCP over proxy.
    for domain in AI_DOMAINS[:5]:
        rules.append(f"AND,((NETWORK,UDP),(DST-PORT,443),(DOMAIN-SUFFIX,{domain})),REJECT")

    # 2. Block WebRTC STUN/TURN UDP ports to prevent local/public IP discovery leaks.
    for port in STUN_PORTS:
        rules.append(f"AND,((NETWORK,UDP),(DST-PORT,{port})),REJECT")

    # 3. Domain + keyword locks
    for domain in AI_DOMAINS:
        rules.append(f"DOMAIN-SUFFIX,{domain},{proxy_group}")
    for kw in AI_DOMAIN_KEYWORDS:
        rules.append(f"DOMAIN-KEYWORD,{kw},{proxy_group}")

    # 4. Process-level locks for chosen clients (desktop / CLI).
    seen_proc = set()
    for cid in selected_clients:
        if cid in ("chrome", "firefox"):
            # Dedicated browser profiles use explicit --proxy-server / user.js so daily browsing stays fast.
            continue
        for pname in DEFAULT_PROCESS_MAP.get(cid, []):
            if pname not in seen_proc:
                rules.append(f"PROCESS-NAME,{pname},{proxy_group}")
                seen_proc.add(pname)

    return rules


def generate_clash_override_js(
    *,
    selected_node: str = "",
    safe_node_names: Optional[Sequence[str]] = None,
    proxy_group: str = "AI-Guard",
    clients: Optional[Sequence[str]] = None,
) -> str:
    """Generate a ready-to-enable Clash Verge / FlClash / Mihomo Party JS Override script."""
    rules = generate_clash_rules(proxy_group=proxy_group, clients=clients)
    preferred_list = []
    if selected_node:
        preferred_list.append(selected_node)
    for n in safe_node_names or []:
        if n and n not in preferred_list:
            preferred_list.append(n)

    preferred_json = json.dumps(preferred_list, ensure_ascii=False, indent=2)
    rules_json = json.dumps(rules, ensure_ascii=False, indent=2)

    return f"""/**
 * AI IP Guard v2 — Clash Verge Rev / Mihomo Party / FlClash 一键覆写脚本
 * 自动锁定出口线路 · 禁 QUIC (UDP/443) · 禁 WebRTC/STUN · 防 DNS 泄露 · 禁用 IPv6
 * 安全设计：{proxy_group} 策略组绝不包含 DIRECT，断线即 REJECT 防漏。
 */

function main(config) {{
  if (!config || typeof config !== "object") return config;

  // 1. 强制关闭 IPv6，防止宽带/热点 IPv6 绕过代理直连泄露
  config.ipv6 = false;

  // 2. 防 DNS 泄露（fake-ip + 加密 DoH 远端解析，避免国内 DNS 暴露访问意图）
  config.dns = Object.assign({{}}, config.dns || {{}}, {{
    enable: true,
    ipv6: false,
    "enhanced-mode": "fake-ip",
    "fake-ip-range": "198.18.0.1/16",
    "respect-rules": true,
    "default-nameserver": ["223.5.5.5", "119.29.29.29"],
    nameserver: [
      "https://cloudflare-dns.com/dns-query",
      "https://dns.google/dns-query"
    ],
    "fallback-filter": {{ geoip: true, "geoip-code": "CN" }}
  }});

  // 3. 过滤高危地区与提示节点，并将用户指定的最优线路排在第一位
  const highRiskRe = /(剩余流量|套餐到期|官网|重置|Expire|Traffic|🇨🇳|🇭🇰|🇲🇴|🇷🇺|🇧🇾|中国|大陆|回国|香港|澳门|俄罗斯|白俄罗斯|Hong\\s*Kong|Macau|Russia|Belarus|(?<![A-Za-z])(CN|HK|MO|RU|BY)(?![A-Za-z]))/i;
  const preferredNodes = {preferred_json};
  const allSafeNodes = (config.proxies || [])
    .map((p) => p && p.name)
    .filter((name) => name && !/^(DIRECT|REJECT)$/i.test(name) && !highRiskRe.test(name));

  const groupMembers = [];
  for (const name of [...preferredNodes, ...allSafeNodes]) {{
    if (name && !groupMembers.includes(name) && (allSafeNodes.includes(name) || preferredNodes.includes(name))) {{
      groupMembers.push(name);
    }}
  }}
  groupMembers.push("REJECT");

  config["proxy-groups"] = (config["proxy-groups"] || []).filter((g) => g && g.name !== {json.dumps(proxy_group)});
  config["proxy-groups"].unshift({{
    name: {json.dumps(proxy_group)},
    type: "select",
    proxies: groupMembers,
  }});

  // 4. 在 rules 最顶部注入防泄露规则（QUIC + STUN + AI/OAuth/Stripe/KYC + 进程锁定）
  const guardRules = {rules_json};
  config.rules = config.rules || [];
  const existing = new Set(config.rules);
  config.rules = [...guardRules.filter((r) => !existing.has(r)), ...config.rules];

  return config;
}}
"""


def generate_clash_yaml_fragment(
    *,
    selected_node: str = "",
    safe_node_names: Optional[Sequence[str]] = None,
    proxy_group: str = "AI-Guard",
    clients: Optional[Sequence[str]] = None,
) -> str:
    """Generate a clean YAML reference fragment (DNS + IPv6 off + group + rules)."""
    rules = generate_clash_rules(proxy_group=proxy_group, clients=clients)
    members: List[str] = []
    if selected_node:
        members.append(selected_node)
    for n in safe_node_names or []:
        if n and n not in members:
            members.append(n)
    members.append("REJECT")

    lines = [
        "# AI IP Guard v2 — Clash / Mihomo 防泄露配置片段（无敏感凭据）",
        "ipv6: false",
        "mode: rule",
        "dns:",
        "  enable: true",
        "  ipv6: false",
        "  enhanced-mode: fake-ip",
        "  fake-ip-range: 198.18.0.1/16",
        "  respect-rules: true",
        "  default-nameserver:",
        "    - 223.5.5.5",
        "    - 119.29.29.29",
        "  nameserver:",
        "    - https://cloudflare-dns.com/dns-query",
        "    - https://dns.google/dns-query",
        "proxy-groups:",
        f"  - name: {json.dumps(proxy_group, ensure_ascii=False)}",
        "    type: select",
        "    proxies:",
    ]
    for m in members:
        lines.append(f"      - {json.dumps(m, ensure_ascii=False)}")
    lines.append("rules:")
    for r in rules:
        lines.append(f"  - {json.dumps(r, ensure_ascii=False)}")
    return "\n".join(lines) + "\n"


def generate_firefox_user_js(proxy_port: int = 7897) -> str:
    """Generate Firefox dedicated-profile user.js locking proxy, disabling WebRTC/QUIC/DoH bypass."""
    return f"""// AI IP Guard v2 — Firefox 专用隔离配置（防 WebRTC / QUIC / DNS / IPv6 泄露）
user_pref("media.peerconnection.enabled", false);
user_pref("media.peerconnection.ice.default_address_only", true);
user_pref("media.peerconnection.ice.no_host", true);
user_pref("media.peerconnection.ice.proxy_only_if_behind_proxy", true);
user_pref("network.http.http3.enable", false);
user_pref("network.dns.disableIPv6", true);
user_pref("network.trr.mode", 5);
user_pref("network.proxy.type", 1);
user_pref("network.proxy.http", "127.0.0.1");
user_pref("network.proxy.http_port", {int(proxy_port)});
user_pref("network.proxy.ssl", "127.0.0.1");
user_pref("network.proxy.ssl_port", {int(proxy_port)});
user_pref("network.proxy.socks", "127.0.0.1");
user_pref("network.proxy.socks_port", {int(proxy_port)});
user_pref("network.proxy.socks_version", 5);
user_pref("network.proxy.socks_remote_dns", true);
user_pref("network.proxy.no_proxies_on", "localhost, 127.0.0.1");
user_pref("privacy.resistFingerprinting", false);
"""


def generate_chromium_launch_args(proxy_port: int = 7897, profile_dir: str = "~/.config/ai-ip-guard/browser-profiles/AI-Dedicated") -> List[str]:
    """Recommended Chromium/Chrome/Edge flags locking proxy, disabling QUIC & non-proxied WebRTC UDP."""
    return [
        f"--user-data-dir={profile_dir}",
        f"--proxy-server=http://127.0.0.1:{int(proxy_port)}",
        "--proxy-bypass-list=<-loopback>",
        "--force-webrtc-ip-handling-policy=disable_non_proxied_udp",
        "--enforce-webrtc-ip-handling-policy",
        "--disable-quic",
    ]


def generate_bundle(
    *,
    output_dir: Path,
    state_dir: Path,
    proxy_mode: str = "clash_api",
    api_url: str = "http://127.0.0.1:9097",
    unix_socket: str = "",
    proxy_port: int = 7897,
    proxy_group: str = "AI-Guard",
    selected_node: str = "",
    safe_node_names: Optional[Sequence[str]] = None,
    allowed_countries: Optional[Sequence[str]] = None,
    forbidden_countries: Optional[Sequence[str]] = None,
    clients: Optional[Sequence[str]] = None,
    require_tun: bool = True,
    enable_exit_ip: bool = True,
) -> Dict[Path, str]:
    """Prepare the full file bundle mapping target Path -> content (zero side effects)."""
    config = build_watchdog_config(
        state_dir=state_dir,
        proxy_mode=proxy_mode,
        api_url=api_url,
        unix_socket=unix_socket,
        proxy_port=proxy_port,
        proxy_group=proxy_group,
        selected_node=selected_node,
        allowed_countries=allowed_countries,
        forbidden_countries=forbidden_countries,
        clients=clients,
        require_tun=require_tun,
        enable_exit_ip=enable_exit_ip,
    )
    override_js = generate_clash_override_js(
        selected_node=selected_node,
        safe_node_names=safe_node_names,
        proxy_group=proxy_group,
        clients=clients,
    )
    yaml_fragment = generate_clash_yaml_fragment(
        selected_node=selected_node,
        safe_node_names=safe_node_names,
        proxy_group=proxy_group,
        clients=clients,
    )
    firefox_user_js = generate_firefox_user_js(proxy_port=proxy_port)
    chromium_flags = "\n".join(generate_chromium_launch_args(proxy_port=proxy_port)) + "\n"

    return {
        output_dir / "config.json": json.dumps(config, indent=2, ensure_ascii=False) + "\n",
        output_dir / "clash-override.js": override_js,
        output_dir / "clash-rules-fragment.yaml": yaml_fragment,
        output_dir / "firefox-ai-user.js": firefox_user_js,
        output_dir / "chromium-flags.txt": chromium_flags,
    }
