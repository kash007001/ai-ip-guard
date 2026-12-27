"""
VPN subscription scanner, multi-format parser, high-risk region filter & node ranker.
Pure Python 3.8+ standard library (supports Clash/Mihomo YAML, Base64, and proxy URIs).
SECURITY: Never returns, prints, or logs raw subscription URLs, passwords, UUIDs, or tokens.
"""

from __future__ import annotations

import base64
import json
import os
import re
import socket
import sys
import time
import urllib.parse
import urllib.request
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from .redact import mask_url, redact_text

# High-risk regions excluded by default for strict AI account IP safety.
DEFAULT_HIGH_RISK_REGIONS = {"CN", "HK", "MO", "RU", "BY", "IR", "KP", "SY", "CU"}

# Preferred safe regions (Tier 1 ranked higher than Tier 2).
TIER1_SAFE_REGIONS = ("KR", "JP", "US", "SG")
TIER2_SAFE_REGIONS = ("TW", "GB", "DE", "NL", "CA", "AU", "FR", "CH", "SE", "FI", "IE", "ES", "IT")

_INFO_NODE_RE = re.compile(
    r"(?i)^(DIRECT|REJECT|REJECT-DROP|PASS)$|(剩余流量|套餐到期|过期时间|官网|重置|更新订阅|距离下次|地址发布|频道|群组|客服|通知|expire|traffic|reset|website|channel)"
)

# Region patterns: match flag emojis, CJK names, English full names, or delimited ISO codes.
_REGION_PATTERNS: List[Tuple[str, re.Pattern[str]]] = [
    ("CN", re.compile(r"🇨🇳|中国|大陆|回国|北京|上海|广州|深圳|杭州|成都|\bchina\b|(?<![A-Za-z])(CN|CHN|BJ|SH|GZ|SZ)(?![A-Za-z])", re.IGNORECASE)),
    ("HK", re.compile(r"🇭🇰|香港|港|\bhong\s*kong\b|(?<![A-Za-z])(HK|HKG)(?![A-Za-z])", re.IGNORECASE)),
    ("MO", re.compile(r"🇲🇴|澳门|澳門|\bmacau\b|\bmacao\b|(?<![A-Za-z])(MO|MAC)(?![A-Za-z])", re.IGNORECASE)),
    ("RU", re.compile(r"🇷🇺|俄罗斯|俄羅斯|俄国|莫斯科|\brussia\b|\bmoscow\b|(?<![A-Za-z])(RU|RUS)(?![A-Za-z])", re.IGNORECASE)),
    ("BY", re.compile(r"🇧🇾|白俄罗斯|白俄羅斯|明斯克|\bbelarus\b|(?<![A-Za-z])(BY|BLR)(?![A-Za-z])", re.IGNORECASE)),
    ("IR", re.compile(r"🇮🇷|伊朗|德黑兰|\biran\b|(?<![A-Za-z])(IR|IRN)(?![A-Za-z])", re.IGNORECASE)),
    ("KP", re.compile(r"🇰🇵|朝鲜|朝鮮|北韩|\bnorth\s*korea\b|(?<![A-Za-z])(KP|PRK)(?![A-Za-z])", re.IGNORECASE)),
    ("SY", re.compile(r"🇸🇾|叙利亚|\bsyria\b|(?<![A-Za-z])(SY|SYR)(?![A-Za-z])", re.IGNORECASE)),
    ("CU", re.compile(r"🇨🇺|古巴|\bcuba\b|(?<![A-Za-z])(CU|CUB)(?![A-Za-z])", re.IGNORECASE)),
    ("KR", re.compile(r"🇰🇷|韩国|韓國|首尔|釜山|\bkorea\b|\bseoul\b|(?<![A-Za-z])(KR|KOR)(?![A-Za-z])", re.IGNORECASE)),
    ("JP", re.compile(r"🇯🇵|日本|东京|大阪|福冈|名古屋|\bjapan\b|\btokyo\b|\bosaka\b|(?<![A-Za-z])(JP|JPN)(?![A-Za-z])", re.IGNORECASE)),
    ("US", re.compile(r"🇺🇸|美国|美國|美西|美东|洛杉矶|硅谷|圣何塞|西雅图|芝加哥|纽约|达拉斯|凤凰城|波特兰|\bunited\s*states\b|\bamerica\b|\blos\s*angeles\b|\bseattle\b|\bnew\s*york\b|\bsilicon\b|(?<![A-Za-z])(US|USA)(?![A-Za-z])", re.IGNORECASE)),
    ("SG", re.compile(r"🇸🇬|新加坡|狮城|\bsingapore\b|(?<![A-Za-z])(SG|SGP)(?![A-Za-z])", re.IGNORECASE)),
    ("TW", re.compile(r"🇹🇼|台湾|台灣|台北|新北|高雄|\btaiwan\b|\btaipei\b|(?<![A-Za-z])(TW|TWN)(?![A-Za-z])", re.IGNORECASE)),
    ("GB", re.compile(r"🇬🇧|英国|英國|伦敦|\bunited\s*kingdom\b|\bbritain\b|\blondon\b|(?<![A-Za-z])(GB|UK|GBR)(?![A-Za-z])", re.IGNORECASE)),
    ("DE", re.compile(r"🇩🇪|德国|德國|法兰克福|\bgermany\b|\bfrankfurt\b|(?<![A-Za-z])(DE|DEU)(?![A-Za-z])", re.IGNORECASE)),
    ("NL", re.compile(r"🇳🇱|荷兰|荷蘭|阿姆斯特丹|\bnetherlands\b|\bamsterdam\b|(?<![A-Za-z])(NL|NLD)(?![A-Za-z])", re.IGNORECASE)),
    ("CA", re.compile(r"🇨🇦|加拿大|多伦多|温哥华|\bcanada\b|\btoronto\b|\bvancouver\b|(?<![A-Za-z])(CA|CAN)(?![A-Za-z])", re.IGNORECASE)),
    ("AU", re.compile(r"🇦🇺|澳大利亚|澳洲|悉尼|墨尔本|\baustralia\b|\bsydney\b|(?<![A-Za-z])(AU|AUS)(?![A-Za-z])", re.IGNORECASE)),
    ("FR", re.compile(r"🇫🇷|法国|法國|巴黎|\bfrance\b|\bparis\b|(?<![A-Za-z])(FR|FRA)(?![A-Za-z])", re.IGNORECASE)),
    ("CH", re.compile(r"🇨🇭|瑞士|苏黎世|\bswitzerland\b|\bzurich\b|(?<![A-Za-z])(CH|CHE)(?![A-Za-z])", re.IGNORECASE)),
    ("SE", re.compile(r"🇸🇪|瑞典|斯德哥尔摩|\bsweden\b|(?<![A-Za-z])(SE|SWE)(?![A-Za-z])", re.IGNORECASE)),
    ("FI", re.compile(r"🇫🇮|芬兰|赫尔辛基|\bfinland\b|(?<![A-Za-z])(FI|FIN)(?![A-Za-z])", re.IGNORECASE)),
    ("IE", re.compile(r"🇮🇪|爱尔兰|都柏林|\bireland\b|(?<![A-Za-z])(IE|IRL)(?![A-Za-z])", re.IGNORECASE)),
    ("ES", re.compile(r"🇪🇸|西班牙|马德里|\bspain\b|(?<![A-Za-z])(ES|ESP)(?![A-Za-z])", re.IGNORECASE)),
    ("IT", re.compile(r"🇮🇹|意大利|米兰|\bitaly\b|(?<![A-Za-z])(IT|ITA)(?![A-Za-z])", re.IGNORECASE)),
]

_CLEAN_BONUS_RE = re.compile(
    r"(?i)(家宽|住宅|isp|residential|static|静态|native|原生|clean|干净|独享|dedicated|premium|iepl|iplc)"
)
_NOISY_PENALTY_RE = re.compile(
    r"(?i)(倍率|0\.1x|0\.2x|5x|10x|game|游戏|下载|download|emby|media|流媒体专用|临时|测试|test)"
)
_PROXY_URI_LINE_RE = re.compile(r"^(ss|ssr|vmess|vless|trojan|hysteria2|hy2|tuic)://", re.IGNORECASE)


@dataclass
class SafeNode:
    """Credential-free metadata for a parsed proxy node."""

    name: str
    protocol: str
    server_masked: str
    port: int
    region: str
    risk_status: str  # "safe_tier1", "safe_tier2", "unknown", "high_risk", "info"
    risk_reason: str
    latency_ms: Optional[float] = None
    reachable: Optional[bool] = None
    score: float = 0.0
    source: str = ""
    _probe_host: str = ""  # internal only; dropped in to_public_dict()

    def to_public_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d.pop("_probe_host", None)
        return d


def mask_host(host: str) -> str:
    """Lightly mask server hostname/IP so raw airport infrastructure stays private."""
    raw = str(host or "").strip()
    if not raw:
        return ""
    if re.match(r"^\d{1,3}(\.\d{1,3}){3}$", raw):
        parts = raw.split(".")
        return f"{parts[0]}.{parts[1]}.*.*"
    if "." in raw:
        labels = raw.split(".")
        if len(labels) >= 2:
            head = labels[0]
            masked_head = head[:2] + "***" if len(head) > 2 else "***"
            return ".".join([masked_head] + labels[1:])
    return "***"


def classify_region(name: str) -> str:
    """Detect ISO region code from a node display name."""
    for code, pat in _REGION_PATTERNS:
        if pat.search(name):
            return code
    return "UNKNOWN"


def default_search_roots(os_name: Optional[str] = None) -> List[Path]:
    """Known local config directories for common proxy clients (only scanned when requested)."""
    home = Path.home()
    eff_os = os_name or sys.platform
    if eff_os == "darwin":
        return [
            home / "Library" / "Application Support" / "io.github.clash-verge-rev.clash-verge-rev" / "profiles",
            home / "Library" / "Application Support" / "mihomo-party" / "profiles",
            home / "Library" / "Application Support" / "com.follow.clash" / "profiles",
            home / ".config" / "clash",
            home / ".config" / "mihomo",
            home / ".config" / "sing-box",
            home / "Library" / "Application Support" / "Surge" / "Profiles",
        ]
    if eff_os == "win32":
        appdata = Path(os.environ.get("APPDATA", home / "AppData" / "Roaming"))
        local = Path(os.environ.get("LOCALAPPDATA", home / "AppData" / "Local"))
        return [
            appdata / "io.github.clash-verge-rev.clash-verge-rev" / "profiles",
            appdata / "mihomo-party" / "profiles",
            appdata / "com.follow.clash" / "profiles",
            home / ".config" / "clash",
            home / ".config" / "mihomo",
            local / "v2rayN",
            Path(r"C:\v2rayN"),
        ]
    return [
        home / ".config" / "clash",
        home / ".config" / "mihomo",
        home / ".config" / "sing-box",
        home / ".local" / "share" / "io.github.clash-verge-rev.clash-verge-rev" / "profiles",
    ]


def _unquote(val: str) -> str:
    s = val.strip()
    if len(s) >= 2 and s[0] == s[-1] and s[0] in ("'", '"'):
        return s[1:-1].strip()
    return s


def _split_top_level_commas(text: str) -> List[str]:
    parts: List[str] = []
    cur: List[str] = []
    quote: Optional[str] = None
    depth = 0
    for ch in text:
        if quote:
            cur.append(ch)
            if ch == quote:
                quote = None
            continue
        if ch in ("'", '"'):
            quote = ch
            cur.append(ch)
        elif ch in ("{", "["):
            depth += 1
            cur.append(ch)
        elif ch in ("}", "]"):
            depth = max(0, depth - 1)
            cur.append(ch)
        elif ch == "," and depth == 0:
            item = "".join(cur).strip()
            if item:
                parts.append(item)
            cur = []
        else:
            cur.append(ch)
    tail = "".join(cur).strip()
    if tail:
        parts.append(tail)
    return parts


def _parse_flow_mapping(body: str) -> Dict[str, str]:
    out: Dict[str, str] = {}
    for pair in _split_top_level_commas(body):
        if ":" not in pair:
            continue
        k, v = pair.split(":", 1)
        out[_unquote(k).lower()] = _unquote(v)
    return out


def parse_clash_yaml_proxies(text: str, source_label: str = "yaml") -> List[Dict[str, Any]]:
    """
    Lightweight pure-stdlib parser for Clash/Mihomo `proxies:` section.
    Handles both inline flow maps (`- {name: ..., server: ..., port: ...}`)
    and indented block mappings (`- name: ...\\n  server: ...\\n  port: ...`).
    Discards all credential fields immediately.
    """
    lines = text.splitlines()
    in_proxies = False
    base_indent = 0
    raw_items: List[Dict[str, str]] = []
    current: Optional[Dict[str, str]] = None

    def _flush() -> None:
        nonlocal current
        if current and current.get("name"):
            raw_items.append(current)
        current = None

    for raw_line in lines:
        stripped = raw_line.strip()
        if not stripped or stripped.startswith("#"):
            continue
        indent = len(raw_line) - len(raw_line.lstrip(" "))

        if not in_proxies:
            if re.match(r"^proxies\s*:\s*$", stripped):
                in_proxies = True
                base_indent = indent
            continue

        # Leaving proxies section when a new top-level key starts.
        if indent <= base_indent and not stripped.startswith("-"):
            _flush()
            in_proxies = False
            continue

        if stripped.startswith("-"):
            _flush()
            after_dash = stripped[1:].strip()
            if after_dash.startswith("{") and after_dash.endswith("}"):
                current = _parse_flow_mapping(after_dash[1:-1])
                _flush()
            elif ":" in after_dash:
                k, v = after_dash.split(":", 1)
                current = {_unquote(k).lower(): _unquote(v)}
            else:
                current = {}
            continue

        if current is not None and ":" in stripped:
            k, v = stripped.split(":", 1)
            key = _unquote(k).lower()
            if key in ("name", "type", "server", "port"):
                current[key] = _unquote(v)

    _flush()

    nodes: List[Dict[str, Any]] = []
    for item in raw_items:
        name = item.get("name", "").strip()
        if not name:
            continue
        try:
            port = int(str(item.get("port", "0")).strip())
        except ValueError:
            port = 0
        nodes.append(
            {
                "name": name,
                "protocol": item.get("type", "unknown").lower(),
                "server": item.get("server", "").strip(),
                "port": port,
                "source": source_label,
            }
        )
    return nodes


def _safe_b64decode(data: str) -> Optional[str]:
    compact = re.sub(r"\s+", "", data.strip())
    if len(compact) < 12 or not re.match(r"^[A-Za-z0-9+/=_\-]+$", compact):
        return None
    pad = (-len(compact)) % 4
    padded = compact + ("=" * pad)
    for decoder in (base64.b64decode, base64.urlsafe_b64decode):
        try:
            decoded = decoder(padded.encode("ascii"))
            text = decoded.decode("utf-8")
            if text:
                return text
        except Exception:
            continue
    return None


def _parse_single_uri(uri: str, source_label: str) -> Optional[Dict[str, Any]]:
    raw = uri.strip()
    if not _PROXY_URI_LINE_RE.match(raw):
        return None
    scheme = raw.split("://", 1)[0].lower()

    if scheme == "vmess":
        payload = raw[len("vmess://"):].split("#", 1)[0]
        decoded = _safe_b64decode(payload)
        if decoded:
            try:
                obj = json.loads(decoded)
                if isinstance(obj, dict):
                    return {
                        "name": str(obj.get("ps") or obj.get("add") or "vmess-node").strip(),
                        "protocol": "vmess",
                        "server": str(obj.get("add") or "").strip(),
                        "port": int(obj.get("port") or 0),
                        "source": source_label,
                    }
            except Exception:
                pass
        return None

    try:
        parts = urllib.parse.urlsplit(raw)
        name = urllib.parse.unquote(parts.fragment).strip() if parts.fragment else ""
        host = parts.hostname or ""
        port = parts.port or 0
        # Handle legacy base64 ss://userinfo@host:port#name vs full base64 ss://BASE64#name
        if scheme == "ss" and not host:
            body = raw[len("ss://"):].split("#", 1)[0]
            decoded = _safe_b64decode(body)
            if decoded and "@" in decoded:
                host_port = decoded.rsplit("@", 1)[1]
                if ":" in host_port:
                    host, p_str = host_port.rsplit(":", 1)
                    port = int(re.sub(r"\D.*$", "", p_str) or "0")
        if not name:
            name = f"{scheme}-{mask_host(host)}" if host else f"{scheme}-node"
        return {
            "name": name,
            "protocol": scheme,
            "server": host,
            "port": port,
            "source": source_label,
        }
    except Exception:
        return None


def parse_subscription_content(content: str, source_label: str = "input") -> List[Dict[str, Any]]:
    """
    Auto-detect and parse Clash/Mihomo YAML, plain URI lists, or Base64 subscription text.
    Never returns passwords, UUIDs, or tokens.
    """
    text = (content or "").strip()
    if not text:
        return []

    # 1. Clash/Mihomo YAML
    if re.search(r"(?m)^\s*proxies\s*:", text):
        nodes = parse_clash_yaml_proxies(text, source_label=source_label)
        if nodes:
            return nodes

    # 2. Direct URI lines
    uri_lines = [line.strip() for line in text.splitlines() if _PROXY_URI_LINE_RE.match(line.strip())]
    if uri_lines:
        parsed = [n for u in uri_lines if (n := _parse_single_uri(u, source_label)) is not None]
        if parsed:
            return parsed

    # 3. Base64-encoded subscription body
    decoded = _safe_b64decode(text)
    if decoded:
        if re.search(r"(?m)^\s*proxies\s*:", decoded):
            return parse_clash_yaml_proxies(decoded, source_label=source_label)
        sub_uris = [line.strip() for line in decoded.splitlines() if _PROXY_URI_LINE_RE.match(line.strip())]
        return [n for u in sub_uris if (n := _parse_single_uri(u, source_label)) is not None]

    # 4. Sing-box JSON outbounds fallback
    if text.startswith("{"):
        try:
            obj = json.loads(text)
            if isinstance(obj, dict) and isinstance(obj.get("outbounds"), list):
                nodes = []
                for ob in obj["outbounds"]:
                    if not isinstance(ob, dict):
                        continue
                    otype = str(ob.get("type", "")).lower()
                    if otype in ("direct", "block", "dns", "selector", "urltest"):
                        continue
                    tag = str(ob.get("tag", "")).strip()
                    if not tag:
                        continue
                    nodes.append(
                        {
                            "name": tag,
                            "protocol": otype,
                            "server": str(ob.get("server", "")).strip(),
                            "port": int(ob.get("server_port") or 0),
                            "source": source_label,
                        }
                    )
                return nodes
        except Exception:
            pass

    return []


def default_tcp_probe(host: str, port: int, timeout: float = 1.2) -> Tuple[bool, Optional[float]]:
    if not host or port <= 0 or port > 65535:
        return False, None
    start = time.monotonic()
    sock: Optional[socket.socket] = None
    try:
        sock = socket.create_connection((host, port), timeout=timeout)
        elapsed = round((time.monotonic() - start) * 1000.0, 1)
        return True, elapsed
    except OSError:
        return False, None
    finally:
        if sock is not None:
            try:
                sock.close()
            except Exception:
                pass


def evaluate_and_rank_nodes(
    raw_nodes: Sequence[Dict[str, Any]],
    *,
    allowed_regions: Optional[Sequence[str]] = None,
    forbidden_regions: Optional[Sequence[str]] = None,
    do_probe: bool = False,
    probe_timeout: float = 1.2,
    probe_fn: Optional[Callable[[str, int, float], Tuple[bool, Optional[float]]]] = None,
) -> Dict[str, Any]:
    """
    Filter info & high-risk nodes, classify region, optionally probe TCP latency,
    and rank safe candidates best-first.
    """
    forbidden = {r.upper() for r in (forbidden_regions if forbidden_regions is not None else DEFAULT_HIGH_RISK_REGIONS)}
    allowed = {r.upper() for r in (allowed_regions or []) if r}
    prober = probe_fn or default_tcp_probe

    safe_nodes: List[SafeNode] = []
    filtered_nodes: List[SafeNode] = []
    seen_names = set()

    for raw in raw_nodes:
        name = str(raw.get("name", "")).strip()
        if not name or name in seen_names:
            continue
        seen_names.add(name)

        protocol = str(raw.get("protocol", "unknown")).lower()
        server = str(raw.get("server", "")).strip()
        port = int(raw.get("port") or 0)
        source = str(raw.get("source", ""))

        if _INFO_NODE_RE.search(name):
            filtered_nodes.append(
                SafeNode(
                    name=name,
                    protocol=protocol,
                    server_masked=mask_host(server),
                    port=port,
                    region="INFO",
                    risk_status="info",
                    risk_reason="非代理提示节点/直连/拒绝项",
                    source=source,
                )
            )
            continue

        region = classify_region(name)
        if region in forbidden:
            filtered_nodes.append(
                SafeNode(
                    name=name,
                    protocol=protocol,
                    server_masked=mask_host(server),
                    port=port,
                    region=region,
                    risk_status="high_risk",
                    risk_reason=f"高危地区 ({region})，已默认隔离",
                    source=source,
                )
            )
            continue

        if allowed and region not in allowed:
            filtered_nodes.append(
                SafeNode(
                    name=name,
                    protocol=protocol,
                    server_masked=mask_host(server),
                    port=port,
                    region=region,
                    risk_status="high_risk",
                    risk_reason=f"不在允许地区列表 {sorted(allowed)} 内",
                    source=source,
                )
            )
            continue

        if region in TIER1_SAFE_REGIONS:
            risk_status = "safe_tier1"
            base_score = 100.0 - (TIER1_SAFE_REGIONS.index(region) * 4.0)
            reason = f"推荐安全地区 ({region})"
        elif region in TIER2_SAFE_REGIONS:
            risk_status = "safe_tier2"
            base_score = 72.0
            reason = f"可用安全地区 ({region})"
        else:
            risk_status = "unknown"
            base_score = 35.0
            reason = "未识别地区，建议人工确认出口国家"

        if _CLEAN_BONUS_RE.search(name):
            base_score += 18.0
            reason += " · 含纯净/家宽/静态特征"
        if _NOISY_PENALTY_RE.search(name):
            base_score -= 15.0

        reachable: Optional[bool] = None
        latency_ms: Optional[float] = None
        if do_probe and server and port > 0:
            reachable, latency_ms = prober(server, port, probe_timeout)
            if reachable and latency_ms is not None:
                # Favor lower latency (capped bonus at 25 pts).
                base_score += max(0.0, 25.0 - min(latency_ms, 500.0) / 20.0)
            elif reachable is False:
                base_score -= 40.0

        safe_nodes.append(
            SafeNode(
                name=name,
                protocol=protocol,
                server_masked=mask_host(server),
                port=port,
                region=region,
                risk_status=risk_status,
                risk_reason=reason,
                latency_ms=latency_ms,
                reachable=reachable,
                score=round(base_score, 1),
                source=source,
                _probe_host=server,
            )
        )

    safe_nodes.sort(
        key=lambda n: (
            0 if n.reachable is True else (1 if n.reachable is None else 2),
            -n.score,
            n.latency_ms if n.latency_ms is not None else 99999.0,
            n.name,
        )
    )

    recommended = safe_nodes[0].to_public_dict() if safe_nodes else None
    return {
        "total_parsed": len(raw_nodes),
        "safe_count": len(safe_nodes),
        "filtered_count": len(filtered_nodes),
        "recommended": recommended,
        "safe_nodes": [n.to_public_dict() for n in safe_nodes],
        "filtered_nodes": [n.to_public_dict() for n in filtered_nodes],
    }


def scan_local_subscriptions(
    search_roots: Optional[Sequence[Path]] = None,
    max_files: int = 20,
    max_bytes: int = 5 * 1024 * 1024,
) -> Dict[str, Any]:
    """
    Scan local proxy profile directories for readable subscription/config files.
    Returns parsed nodes without exposing credentials.
    """
    roots = list(search_roots) if search_roots is not None else default_search_roots()
    scanned_files: List[Dict[str, Any]] = []
    all_raw_nodes: List[Dict[str, Any]] = []

    exts = {".yaml", ".yml", ".conf", ".json", ".txt"}
    for root in roots:
        if not root.exists() or not root.is_dir():
            continue
        for path in sorted(root.rglob("*")):
            if len(scanned_files) >= max_files:
                break
            if not path.is_file() or path.suffix.lower() not in exts:
                continue
            try:
                if path.stat().st_size > max_bytes:
                    continue
                content = path.read_text(encoding="utf-8", errors="ignore")
            except OSError:
                continue
            parsed = parse_subscription_content(content, source_label=path.name)
            if parsed:
                scanned_files.append({"file": path.name, "node_count": len(parsed)})
                all_raw_nodes.extend(parsed)

    return {"scanned_files": scanned_files, "raw_nodes": all_raw_nodes}


def fetch_subscription_url(url: str, timeout: float = 12.0) -> Tuple[Optional[str], str]:
    """Fetch a subscription URL over HTTPS while ensuring the URL/token is never leaked in errors."""
    raw = (url or "").strip()
    if not raw.startswith(("https://", "http://")):
        return None, "invalid_scheme"
    masked = mask_url(raw)
    req = urllib.request.Request(raw, headers={"User-Agent": "clash-verge/v2.2.3"})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            if resp.status != 200:
                return None, f"fetch_failed:{masked}:http_{resp.status}"
            return resp.read().decode("utf-8", errors="replace"), ""
    except Exception as exc:
        return None, f"fetch_failed:{masked}:{redact_text(type(exc).__name__)}"


def select_node_interactive(ranked_safe_nodes: Sequence[Dict[str, Any]], max_display: int = 20) -> Optional[str]:
    """Allow interactive manual selection (or Enter for top recommended node)."""
    if not ranked_safe_nodes:
        return None
    shown = list(ranked_safe_nodes[:max_display])
    print("\n=== 可用安全出口节点（已自动过滤高危地区与提示节点）===")
    for idx, node in enumerate(shown, start=1):
        lat = f"{node['latency_ms']:.0f}ms" if node.get("latency_ms") is not None else "未测速"
        tag = "★ 推荐" if idx == 1 else f"  #{idx:2d}"
        print(f"  [{idx:2d}] {tag} | [{node['region']}] {node['name']} ({node['protocol']}, {lat}, 分数 {node['score']})")
    try:
        raw = input(f"\n请输入节点编号选择出口线路 [默认 1: {shown[0]['name']}]: ").strip()
    except EOFError:
        raw = ""
    if not raw:
        return shown[0]["name"]
    if raw.isdigit():
        idx = int(raw)
        if 1 <= idx <= len(shown):
            return shown[idx - 1]["name"]
    # Allow exact node name match as fallback
    for node in ranked_safe_nodes:
        if node["name"] == raw:
            return node["name"]
    return shown[0]["name"]
