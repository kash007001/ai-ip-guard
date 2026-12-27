"""
Mainland China direct-access mirror catalog, latency selector, and install plan builder.
All downloads require explicit confirmation and never execute silently in dry-run mode.
"""

from __future__ import annotations

import hashlib
import os
import platform
import time
import urllib.error
import urllib.request
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Tuple

# Multiple mainland-accessible GitHub Release accelerator mirrors + official direct fallback.
GITHUB_RELEASE_MIRRORS: List[Dict[str, str]] = [
    {"id": "ghfast", "name": "GHFast 镜像加速", "prefix": "https://ghfast.top/"},
    {"id": "ghproxy_net", "name": "GHProxy.net 镜像", "prefix": "https://ghproxy.net/"},
    {"id": "gh_proxy_com", "name": "GH-Proxy 镜像", "prefix": "https://gh-proxy.com/"},
    {"id": "official", "name": "GitHub 官方直连", "prefix": ""},
]

HOMEBREW_MIRRORS: List[Dict[str, Any]] = [
    {
        "id": "tsinghua",
        "name": "清华大学 TUNA 源",
        "env": {
            "HOMEBREW_BREW_GIT_REMOTE": "https://mirrors.tuna.tsinghua.edu.cn/git/homebrew/brew.git",
            "HOMEBREW_CORE_GIT_REMOTE": "https://mirrors.tuna.tsinghua.edu.cn/git/homebrew/homebrew-core.git",
            "HOMEBREW_API_DOMAIN": "https://mirrors.tuna.tsinghua.edu.cn/homebrew-bottles/api",
            "HOMEBREW_BOTTLE_DOMAIN": "https://mirrors.tuna.tsinghua.edu.cn/homebrew-bottles",
        },
        "probe_url": "https://mirrors.tuna.tsinghua.edu.cn/homebrew-bottles/api/formula.jws.json",
    },
    {
        "id": "ustc",
        "name": "中科大 USTC 源",
        "env": {
            "HOMEBREW_BREW_GIT_REMOTE": "https://mirrors.ustc.edu.cn/brew.git",
            "HOMEBREW_CORE_GIT_REMOTE": "https://mirrors.ustc.edu.cn/homebrew-core.git",
            "HOMEBREW_API_DOMAIN": "https://mirrors.ustc.edu.cn/homebrew-bottles/api",
            "HOMEBREW_BOTTLE_DOMAIN": "https://mirrors.ustc.edu.cn/homebrew-bottles",
        },
        "probe_url": "https://mirrors.ustc.edu.cn/homebrew-bottles/api/formula.jws.json",
    },
    {
        "id": "official",
        "name": "Homebrew 官方源",
        "env": {},
        "probe_url": "https://formulae.brew.sh/api/formula.jws.json",
    },
]

PYPI_MIRRORS: List[Dict[str, str]] = [
    {"id": "tsinghua", "name": "清华大学 TUNA PyPI", "url": "https://pypi.tuna.tsinghua.edu.cn/simple"},
    {"id": "aliyun", "name": "阿里云 PyPI", "url": "https://mirrors.aliyun.com/pypi/simple"},
    {"id": "ustc", "name": "中科大 USTC PyPI", "url": "https://mirrors.ustc.edu.cn/pypi/simple"},
    {"id": "official", "name": "PyPI 官方源", "url": "https://pypi.org/simple"},
]

# Software catalog with official GitHub releases and package-manager hints.
SOFTWARE_CATALOG: Dict[str, Dict[str, Any]] = {
    "clash-verge-rev": {
        "display_name": "Clash Verge Rev",
        "purpose": "主流代理客户端（支持 Clash/Mihomo YAML、TUN 虚拟网卡、JS 覆写脚本）",
        "required": True,
        "repo": "clash-verge-rev/clash-verge-rev",
        "platforms": {
            "macos_arm64": {
                "asset_hint": "aarch64.dmg",
                "official_url": "https://github.com/clash-verge-rev/clash-verge-rev/releases/latest",
                "brew_cmd": "brew install --cask clash-verge-rev",
            },
            "macos_x86_64": {
                "asset_hint": "x64.dmg",
                "official_url": "https://github.com/clash-verge-rev/clash-verge-rev/releases/latest",
                "brew_cmd": "brew install --cask clash-verge-rev",
            },
            "windows_x86_64": {
                "asset_hint": "x64-setup.exe",
                "official_url": "https://github.com/clash-verge-rev/clash-verge-rev/releases/latest",
                "winget_cmd": "winget install --id ClashVergeRev.ClashVergeRev -e",
            },
        },
        "direct_download_examples": {
            "macos_arm64": "https://github.com/clash-verge-rev/clash-verge-rev/releases/download/v2.2.3/Clash.Verge_2.2.3_aarch64.dmg",
            "macos_x86_64": "https://github.com/clash-verge-rev/clash-verge-rev/releases/download/v2.2.3/Clash.Verge_2.2.3_x64.dmg",
            "windows_x86_64": "https://github.com/clash-verge-rev/clash-verge-rev/releases/download/v2.2.3/Clash.Verge_2.2.3_x64-setup.exe",
        },
    },
    "lulu": {
        "display_name": "LuLu 防火墙",
        "purpose": "macOS 免费开源出站防火墙（底层物理拦截 AI 软件直连公网）",
        "required": False,
        "platforms": {
            "macos_arm64": {
                "asset_hint": "LuLu.dmg",
                "official_url": "https://github.com/objective-see/LuLu/releases/latest",
                "brew_cmd": "brew install --cask lulu",
            },
            "macos_x86_64": {
                "asset_hint": "LuLu.dmg",
                "official_url": "https://github.com/objective-see/LuLu/releases/latest",
                "brew_cmd": "brew install --cask lulu",
            },
        },
        "direct_download_examples": {
            "macos_arm64": "https://github.com/objective-see/LuLu/releases/download/v3.1.2/LuLu_3.1.2.dmg",
            "macos_x86_64": "https://github.com/objective-see/LuLu/releases/download/v3.1.2/LuLu_3.1.2.dmg",
        },
    },
    "python3": {
        "display_name": "Python 3.11+",
        "purpose": "运行 AI IP Guard 看门狗与自动化配置引擎（仅使用标准库，零额外 pip 依赖）",
        "required": True,
        "platforms": {
            "macos_arm64": {
                "official_url": "https://www.python.org/downloads/macos/",
                "brew_cmd": "brew install python@3.11",
            },
            "macos_x86_64": {
                "official_url": "https://www.python.org/downloads/macos/",
                "brew_cmd": "brew install python@3.11",
            },
            "windows_x86_64": {
                "official_url": "https://www.python.org/downloads/windows/",
                "winget_cmd": "winget install --id Python.Python.3.11 -e",
            },
        },
        "direct_download_examples": {
            "windows_x86_64": "https://mirrors.huaweicloud.com/python/3.11.9/python-3.11.9-amd64.exe",
        },
    },
}


@dataclass
class MirrorProbeResult:
    group: str
    id: str
    name: str
    url: str
    reachable: bool
    latency_ms: Optional[float]
    error: str = ""

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def normalize_platform_key(os_name: Optional[str] = None, machine: Optional[str] = None) -> str:
    sys_name = (os_name or platform.system()).lower()
    arch = (machine or platform.machine()).lower()
    is_arm = any(tok in arch for tok in ("arm64", "aarch64"))
    if "darwin" in sys_name or "mac" in sys_name:
        return "macos_arm64" if is_arm else "macos_x86_64"
    if "win" in sys_name:
        return "windows_arm64" if is_arm else "windows_x86_64"
    return "linux_arm64" if is_arm else "linux_x86_64"


def expand_github_url(url: str, mirror_prefix: str) -> str:
    """Apply a GitHub mirror prefix safely to a github.com URL."""
    raw = str(url or "").strip()
    if not raw or not mirror_prefix:
        return raw
    if not raw.startswith("https://github.com/"):
        return raw
    if raw.startswith(mirror_prefix):
        return raw
    return mirror_prefix.rstrip("/") + "/" + raw


def default_http_probe(url: str, timeout: float = 2.5) -> Tuple[bool, Optional[float], str]:
    start = time.monotonic()
    req = urllib.request.Request(
        url,
        method="HEAD",
        headers={"User-Agent": "ai-ip-guard/2.0"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            ok = 200 <= resp.status < 400
            elapsed = round((time.monotonic() - start) * 1000.0, 1)
            return ok, elapsed, "" if ok else f"http_{resp.status}"
    except urllib.error.HTTPError as exc:
        # Many mirrors return 403/405 for HEAD on root path while remaining online.
        elapsed = round((time.monotonic() - start) * 1000.0, 1)
        if exc.code in (403, 405, 301, 302):
            return True, elapsed, f"http_{exc.code}"
        return False, elapsed, f"http_{exc.code}"
    except Exception as exc:
        return False, None, type(exc).__name__


def probe_mirrors(
    do_probe: bool = True,
    timeout: float = 2.5,
    probe_fn: Optional[Callable[[str, float], Tuple[bool, Optional[float], str]]] = None,
) -> Dict[str, List[Dict[str, Any]]]:
    """
    Probe GitHub, Homebrew, and PyPI mirrors and rank reachable ones by lowest latency.
    When do_probe=False, returns default Mainland-first priority order offline.
    """
    prober = probe_fn or default_http_probe

    def _run_group(
        group_name: str,
        entries: List[Dict[str, Any]],
        url_getter: Callable[[Dict[str, Any]], str],
    ) -> List[Dict[str, Any]]:
        results: List[MirrorProbeResult] = []
        for entry in entries:
            probe_url = url_getter(entry)
            if not do_probe:
                results.append(
                    MirrorProbeResult(
                        group=group_name,
                        id=entry["id"],
                        name=entry["name"],
                        url=probe_url,
                        reachable=False,
                        latency_ms=None,
                        error="probe_skipped",
                    )
                )
            else:
                ok, latency, err = prober(probe_url, timeout)
                results.append(
                    MirrorProbeResult(
                        group=group_name,
                        id=entry["id"],
                        name=entry["name"],
                        url=probe_url,
                        reachable=ok,
                        latency_ms=latency,
                        error=err,
                    )
                )
        if do_probe:
            results.sort(
                key=lambda r: (
                    0 if r.reachable else 1,
                    r.latency_ms if r.latency_ms is not None else 999999.0,
                )
            )
        return [r.to_dict() for r in results]

    return {
        "github": _run_group(
            "github",
            GITHUB_RELEASE_MIRRORS,
            lambda e: (e["prefix"] or "https://github.com/").rstrip("/") + "/",
        ),
        "homebrew": _run_group("homebrew", HOMEBREW_MIRRORS, lambda e: e["probe_url"]),
        "pypi": _run_group("pypi", PYPI_MIRRORS, lambda e: e["url"]),
    }


def select_best_github_prefix(mirror_report: Dict[str, List[Dict[str, Any]]]) -> str:
    """Choose fastest reachable GitHub mirror prefix, falling back to first Mainland mirror."""
    by_id = {item["id"]: item["prefix"] for item in GITHUB_RELEASE_MIRRORS}
    entries = mirror_report.get("github", [])
    for entry in entries:
        if entry.get("reachable"):
            return by_id.get(entry["id"], "")
    return GITHUB_RELEASE_MIRRORS[0]["prefix"]


def build_install_plan(
    missing_items: List[str],
    os_name: Optional[str] = None,
    machine: Optional[str] = None,
    mirror_report: Optional[Dict[str, List[Dict[str, Any]]]] = None,
) -> Dict[str, Any]:
    """
    Build an explicit, user-reviewable software installation plan with Mainland mirrors
    and official fallbacks. Never executes installations automatically.
    """
    plat_key = normalize_platform_key(os_name, machine)
    report = mirror_report or probe_mirrors(do_probe=False)
    best_prefix = select_best_github_prefix(report)

    best_brew = HOMEBREW_MIRRORS[0]
    for entry in report.get("homebrew", []):
        if entry.get("reachable"):
            found = next((m for m in HOMEBREW_MIRRORS if m["id"] == entry["id"]), None)
            if found:
                best_brew = found
                break

    best_pypi = PYPI_MIRRORS[0]
    for entry in report.get("pypi", []):
        if entry.get("reachable"):
            found = next((m for m in PYPI_MIRRORS if m["id"] == entry["id"]), None)
            if found:
                best_pypi = found
                break

    items: List[Dict[str, Any]] = []
    for pkg_id in missing_items:
        spec = SOFTWARE_CATALOG.get(pkg_id)
        if not spec:
            continue
        plat_spec = spec.get("platforms", {}).get(plat_key)
        if not plat_spec:
            continue
        example_url = spec.get("direct_download_examples", {}).get(plat_key, "")
        candidate_urls: List[Dict[str, str]] = []
        if example_url:
            if example_url.startswith("https://github.com/"):
                for m in GITHUB_RELEASE_MIRRORS:
                    candidate_urls.append(
                        {
                            "mirror_id": m["id"],
                            "mirror_name": m["name"],
                            "url": expand_github_url(example_url, m["prefix"]),
                        }
                    )
            else:
                candidate_urls.append(
                    {"mirror_id": "china_mirror", "mirror_name": "国内直连源", "url": example_url}
                )
        items.append(
            {
                "id": pkg_id,
                "display_name": spec["display_name"],
                "purpose": spec["purpose"],
                "required": bool(spec.get("required", False)),
                "platform": plat_key,
                "official_url": plat_spec.get("official_url", ""),
                "package_manager_cmd": plat_spec.get("brew_cmd") or plat_spec.get("winget_cmd") or "",
                "recommended_mirror_url": expand_github_url(example_url, best_prefix) if example_url else "",
                "fallback_urls": candidate_urls,
                "notes": (
                    "下载完成后如 macOS 提示“已损坏/无法验证开发者”，可执行 xattr -cr <App路径> 并在系统设置→隐私与安全性中放行。"
                    if plat_key.startswith("macos")
                    else "安装时请留意 Windows SmartScreen/UAC 提示，确认来源后点击“仍要运行/是”。"
                ),
            }
        )

    return {
        "platform": plat_key,
        "confirm_required": True,
        "preferred_github_mirror_prefix": best_prefix,
        "homebrew_mirror_env": best_brew["env"],
        "homebrew_mirror_name": best_brew["name"],
        "pypi_mirror_url": best_pypi["url"],
        "pypi_mirror_name": best_pypi["name"],
        "items": items,
        "note": "AI IP Guard 核心引擎仅使用 Python 标准库（零 pip 依赖）。PyPI 清华源仅在用户额外需要第三方工具时备用。",
    }


def download_with_fallback(
    urls: List[str],
    dest_path: Path,
    expected_sha256: str = "",
    timeout: float = 30.0,
    dry_run: bool = True,
) -> Dict[str, Any]:
    """
    Download a file trying Mainland mirrors first and falling back to official URL.
    In dry_run mode, returns the planned attempt order without network I/O.
    """
    if dry_run:
        return {
            "ok": True,
            "dry_run": True,
            "dest_path": str(dest_path),
            "would_try": list(urls),
            "used_url": "",
        }

    errors: List[Dict[str, str]] = []
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path = dest_path.with_suffix(dest_path.suffix + ".part")

    for url in urls:
        if not url.startswith("https://"):
            errors.append({"url": url, "error": "non_https_rejected"})
            continue
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "ai-ip-guard/2.0"})
            hasher = hashlib.sha256()
            with urllib.request.urlopen(req, timeout=timeout) as resp, tmp_path.open("wb") as fh:
                while True:
                    chunk = resp.read(65536)
                    if not chunk:
                        break
                    fh.write(chunk)
                    hasher.update(chunk)
            digest = hasher.hexdigest()
            if expected_sha256 and digest.lower() != expected_sha256.lower():
                tmp_path.unlink(missing_ok=True)
                errors.append({"url": url, "error": "sha256_mismatch"})
                continue
            os.replace(tmp_path, dest_path)
            return {
                "ok": True,
                "dry_run": False,
                "dest_path": str(dest_path),
                "used_url": url,
                "sha256": digest,
                "errors": errors,
            }
        except Exception as exc:
            tmp_path.unlink(missing_ok=True)
            errors.append({"url": url, "error": f"{type(exc).__name__}: {exc}"})

    return {
        "ok": False,
        "dry_run": False,
        "dest_path": str(dest_path),
        "used_url": "",
        "errors": errors,
    }
