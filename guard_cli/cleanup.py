"""
Claude Desktop read-only privacy audit & safe local session/cache cleanup.

Design principles:
- Purely defensive & read-only for privacy auditing (no binary patching, spoofing, or bypasses).
- Dry-run by default for cleanup; --apply quarantines targeted caches/cookies/profiles into a
  timestamped backup directory so nothing is silently lost.
- Never touches hardware identifiers, system GUIDs, or unrelated user files.
"""

from __future__ import annotations

import datetime as _dt
import os
import plistlib
import re
import shutil
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

SAFE_CLAUDE_DESKTOP_VERSION: Tuple[int, ...] = (20, 3155, 2)
LEGACY_SCANNER_FILENAMES = ("umber-finch.bin",)


def parse_version(version_str: str) -> Optional[Tuple[int, ...]]:
    """Extract numeric version tuple like '20.3155.2' -> (20, 3155, 2)."""
    match = re.search(r"(\d+(?:\.\d+){1,3})", str(version_str or ""))
    if not match:
        return None
    try:
        return tuple(int(part) for part in match.group(1).split("."))
    except ValueError:
        return None


def _compare_versions(a: Tuple[int, ...], b: Tuple[int, ...]) -> int:
    max_len = max(len(a), len(b))
    pa = a + (0,) * (max_len - len(a))
    pb = b + (0,) * (max_len - len(b))
    if pa < pb:
        return -1
    if pa > pb:
        return 1
    return 0


def _default_claude_app_paths(os_name: str) -> List[Path]:
    if os_name == "darwin":
        return [
            Path("/Applications/Claude.app"),
            Path.home() / "Applications" / "Claude.app",
        ]
    if os_name == "win32":
        local_app = Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData" / "Local")))
        prog = Path(os.environ.get("PROGRAMFILES", r"C:\Program Files"))
        prog86 = Path(os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)"))
        return [
            local_app / "AnthropicClaude",
            local_app / "Programs" / "claude-desktop",
            prog / "Claude",
            prog86 / "Claude",
        ]
    return [
        Path("/opt/Claude"),
        Path.home() / ".local" / "share" / "claude",
    ]


def _read_app_version(app_path: Path) -> str:
    # macOS .app bundle Info.plist
    info_plist = app_path / "Contents" / "Info.plist"
    if info_plist.exists():
        try:
            with info_plist.open("rb") as fh:
                data = plistlib.load(fh)
            for key in ("CFBundleShortVersionString", "CFBundleVersion"):
                val = str(data.get(key) or "").strip()
                if val:
                    return val
        except Exception:
            pass

    # Windows Squirrel app-<version> subdirectories
    try:
        candidates = []
        if app_path.is_dir():
            for child in app_path.iterdir():
                if child.is_dir() and child.name.lower().startswith("app-"):
                    ver = parse_version(child.name)
                    if ver:
                        candidates.append((ver, child.name[4:]))
        if candidates:
            candidates.sort(key=lambda item: item[0], reverse=True)
            return candidates[0][1]
    except OSError:
        pass

    # Generic VERSION file fallback (useful for tests & portable builds)
    ver_file = app_path / "VERSION"
    if ver_file.exists():
        try:
            return ver_file.read_text(encoding="utf-8", errors="ignore").strip()
        except OSError:
            pass
    return ""


def _scan_legacy_artifacts(app_path: Path, max_depth: int = 8) -> List[str]:
    """Read-only search for known legacy telemetry/scanner binaries inside app bundle."""
    found: List[str] = []
    targets = {name.lower() for name in LEGACY_SCANNER_FILENAMES}
    if not app_path.exists():
        return found
    base_parts = len(app_path.parts)
    for root, dirs, files in os.walk(app_path):
        depth = len(Path(root).parts) - base_parts
        if depth > max_depth:
            dirs[:] = []
            continue
        for fname in files:
            if fname.lower() in targets:
                found.append(str(Path(root) / fname))
    return found


def audit_claude_desktop(
    *,
    os_name: Optional[str] = None,
    search_paths: Optional[Sequence[Path]] = None,
) -> Dict[str, Any]:
    """
    Read-only audit of installed Claude Desktop version and legacy Umber Finch binary.
    Safe to run anywhere; never modifies or patches the app.
    """
    platform_key = os_name or sys.platform
    candidates = [Path(p) for p in search_paths] if search_paths is not None else _default_claude_app_paths(platform_key)
    existing = [p for p in candidates if p.exists()]

    if not existing:
        return {
            "name": "claude_desktop_privacy",
            "status": "PASS",
            "installed": False,
            "version": "",
            "app_paths": [],
            "legacy_artifacts": [],
            "safe_baseline": "20.3155.2",
            "detail": "未检测到 Claude 桌面客户端（推荐继续使用隔离浏览器访问网页版，隐私隔离效果最佳）。",
            "recommendations": [
                "如仅需日常对话，优先使用 safe_browser.py 隔离浏览器访问 claude.ai，可天然隔绝本机系统环境读取。"
            ],
        }

    legacy_hits: List[str] = []
    detected_versions: List[str] = []
    for app_path in existing:
        ver = _read_app_version(app_path)
        if ver:
            detected_versions.append(ver)
        legacy_hits.extend(_scan_legacy_artifacts(app_path))

    best_version = detected_versions[0] if detected_versions else ""
    parsed_ver = parse_version(best_version)
    is_outdated = parsed_ver is not None and _compare_versions(parsed_ver, SAFE_CLAUDE_DESKTOP_VERSION) < 0

    recommendations = [
        "代理/防火墙只能保护网络出口，无法阻止桌面客户端读取本机信息；敏感账号建议优先用隔离浏览器网页版。"
    ]
    if legacy_hits:
        recommendations.insert(0, "立即将 Claude 桌面版升级到官方最新版本（>= 20.3155.2），彻底移除旧版遗留模块。")
        return {
            "name": "claude_desktop_privacy",
            "status": "FAIL",
            "installed": True,
            "version": best_version,
            "app_paths": [str(p) for p in existing],
            "legacy_artifacts": legacy_hits,
            "safe_baseline": "20.3155.2",
            "detail": f"检测到旧版遗留检测文件：{', '.join(Path(h).name for h in legacy_hits)}（当前版本: {best_version or '未知'}）。请立即升级至 >= 20.3155.2。",
            "recommendations": recommendations,
        }

    if is_outdated:
        recommendations.insert(0, "建议立即升级 Claude 桌面版至 >= 20.3155.2（该版本起已确认移除 umber-finch.bin）。")
        return {
            "name": "claude_desktop_privacy",
            "status": "WARN",
            "installed": True,
            "version": best_version,
            "app_paths": [str(p) for p in existing],
            "legacy_artifacts": [],
            "safe_baseline": "20.3155.2",
            "detail": f"未扫到 umber-finch.bin，但版本 {best_version} 低于安全基线 20.3155.2，建议升级客户端。",
            "recommendations": recommendations,
        }

    return {
        "name": "claude_desktop_privacy",
        "status": "PASS",
        "installed": True,
        "version": best_version,
        "app_paths": [str(p) for p in existing],
        "legacy_artifacts": [],
        "safe_baseline": "20.3155.2",
        "detail": (
            f"Claude 桌面版版本 {best_version or '未知'} 未发现 umber-finch.bin 遗留检测模块。"
            + ("（已达到 >= 20.3155.2 安全基线）" if parsed_ver else "（无法自动读取版本号，请手动确认已是最新版）")
        ),
        "recommendations": recommendations,
    }


def _path_stats(path: Path) -> Tuple[int, int]:
    """Return (file_count, total_bytes) safely."""
    if not path.exists():
        return 0, 0
    if path.is_file() or path.is_symlink():
        try:
            return 1, path.stat().st_size
        except OSError:
            return 1, 0
    count = 0
    total = 0
    for root, _dirs, files in os.walk(path):
        for fname in files:
            count += 1
            try:
                total += (Path(root) / fname).stat().st_size
            except OSError:
                pass
    return count, total


def discover_cleanup_targets(
    *,
    os_name: Optional[str] = None,
    home_dir: Optional[Path] = None,
    include_cli_session: bool = False,
) -> List[Dict[str, Any]]:
    """
    Discover standard leftover Claude/browser cache, cookie, and session paths on disk.
    Never touches hardware IDs or unrelated applications.
    """
    platform_key = os_name or sys.platform
    home = Path(home_dir) if home_dir is not None else Path.home()
    candidates: List[Tuple[str, str, Path]] = []

    if platform_key == "darwin":
        lib = home / "Library"
        candidates.extend(
            [
                ("desktop_data", "Claude 桌面端缓存与登录态", lib / "Application Support" / "Claude"),
                ("desktop_cache", "Claude 桌面端临时缓存", lib / "Caches" / "com.anthropic.claudefordesktop"),
                ("desktop_cache", "Claude 桌面端 ShipIt 更新缓存", lib / "Caches" / "com.anthropic.claudefordesktop.ShipIt"),
                ("desktop_logs", "Claude 桌面端日志", lib / "Logs" / "Claude"),
                ("desktop_state", "Claude 窗口恢复状态", lib / "Saved Application State" / "com.anthropic.claudefordesktop.savedState"),
                ("desktop_prefs", "Claude 桌面端偏好设置", lib / "Preferences" / "com.anthropic.claudefordesktop.plist"),
            ]
        )
    elif platform_key == "win32":
        appdata = home / "AppData" / "Roaming"
        localapp = home / "AppData" / "Local"
        candidates.extend(
            [
                ("desktop_data", "Claude 桌面端缓存与登录态", appdata / "Claude"),
                ("desktop_cache", "Claude 桌面端本地缓存", localapp / "Claude"),
                ("desktop_cache", "Claude 桌面端更新缓存", localapp / "AnthropicClaude" / "packages"),
            ]
        )
    else:
        candidates.extend(
            [
                ("desktop_data", "Claude 桌面端配置与缓存", home / ".config" / "Claude"),
                ("desktop_cache", "Claude 桌面端缓存", home / ".cache" / "Claude"),
            ]
        )

    # Cross-platform isolated browser profiles created by ai-ip-guard
    profiles_dir = home / ".config" / "ai-ip-guard" / "browser-profiles"
    if profiles_dir.exists():
        for child in sorted(profiles_dir.iterdir()):
            if child.is_dir():
                candidates.append(("isolated_browser", f"隔离浏览器配置 ({child.name})", child))

    # Safe Claude CLI caches (explicitly skips ~/.claude/settings.json and user rules!)
    claude_dot = home / ".claude"
    candidates.extend(
        [
            ("cli_cache", "Claude CLI 缓存", claude_dot / "cache"),
            ("cli_cache", "Claude CLI 统计/实验缓存 (statsig)", claude_dot / "statsig"),
            ("cli_cache", "Claude CLI 运行日志", claude_dot / "logs"),
            ("cli_cache", "Claude CLI 会话暂存 (todos)", claude_dot / "todos"),
        ]
    )

    if include_cli_session:
        candidates.append(("cli_session", "Claude CLI 旧登录状态 (.claude.json)", home / ".claude.json"))

    results: List[Dict[str, Any]] = []
    seen = set()
    for category, label, path in candidates:
        key = str(path)
        if key in seen or not path.exists():
            continue
        seen.add(key)
        file_count, size_bytes = _path_stats(path)
        results.append(
            {
                "category": category,
                "label": label,
                "path": key,
                "is_dir": path.is_dir(),
                "file_count": file_count,
                "size_bytes": size_bytes,
                "size_human": _fmt_bytes(size_bytes),
            }
        )
    return results


def _fmt_bytes(num: int) -> str:
    value = float(num)
    for unit in ("B", "KB", "MB", "GB"):
        if value < 1024.0 or unit == "GB":
            return f"{value:.1f} {unit}" if unit != "B" else f"{int(value)} B"
        value /= 1024.0
    return f"{num} B"


def run_cleanup(
    targets: Sequence[Dict[str, Any]],
    *,
    state_dir: Path,
    dry_run: bool = True,
    backup_first: bool = True,
) -> Dict[str, Any]:
    """
    Preview (dry_run=True) or quarantine-clean leftover Claude caches/sessions.
    When backup_first=True (default), moves targeted items into a timestamped backup folder
    under state_dir/cleanup-backups/<timestamp>/ so everything remains recoverable.
    """
    total_bytes = sum(int(t.get("size_bytes", 0)) for t in targets)
    total_files = sum(int(t.get("file_count", 0)) for t in targets)

    if dry_run or not targets:
        return {
            "ok": True,
            "dry_run": bool(dry_run),
            "target_count": len(targets),
            "total_files": total_files,
            "total_bytes": total_bytes,
            "total_human": _fmt_bytes(total_bytes),
            "backup_dir": "",
            "cleaned": [t["path"] for t in targets],
            "failed": [],
            "targets": list(targets),
            "note": (
                "演练模式（dry-run）：未移动或删除任何文件。确认后请加 --apply 执行清理（默认先隔离备份到安全目录，可随时找回）。"
                if dry_run
                else "未发现需要清理的残留缓存或旧登录态。"
            ),
        }

    stamp = _dt.datetime.now().strftime("%Y%m%d-%H%M%S")
    backup_dir = Path(state_dir) / "cleanup-backups" / stamp
    if backup_first:
        backup_dir.mkdir(parents=True, exist_ok=True)

    cleaned: List[str] = []
    failed: List[Dict[str, str]] = []

    for idx, item in enumerate(targets):
        src = Path(item["path"])
        if not src.exists():
            continue
        try:
            if backup_first:
                safe_name = f"{idx:02d}_{item['category']}_{src.name}"
                dest = backup_dir / safe_name
                shutil.move(str(src), str(dest))
            else:
                if src.is_dir() and not src.is_symlink():
                    shutil.rmtree(src)
                else:
                    src.unlink()
            cleaned.append(str(src))
        except Exception as exc:
            failed.append({"path": str(src), "error": f"{type(exc).__name__}: {exc}"})

    return {
        "ok": len(failed) == 0,
        "dry_run": False,
        "target_count": len(targets),
        "total_files": total_files,
        "total_bytes": total_bytes,
        "total_human": _fmt_bytes(total_bytes),
        "backup_dir": str(backup_dir) if backup_first else "",
        "cleaned": cleaned,
        "failed": failed,
        "targets": list(targets),
        "note": (
            f"已安全隔离 {len(cleaned)} 项残留数据到备份目录（可随时找回）。不会修改任何硬件指纹或系统标识符。"
            if backup_first
            else f"已直接清理 {len(cleaned)} 项残留数据。"
        ),
    }


def format_privacy_report(audit: Dict[str, Any]) -> str:
    badge = {"PASS": "[PASS]", "WARN": "[WARN]", "FAIL": "[FAIL]"}.get(audit.get("status", ""), "[INFO]")
    lines = [
        "=== Claude 桌面端隐私体检（只读，不修改程序）===",
        f"状态: {badge} | 已安装: {'是' if audit.get('installed') else '否'} | 版本: {audit.get('version') or '未检测到'} | 安全基线: >= {audit.get('safe_baseline', '20.3155.2')}",
        f"结论: {audit.get('detail', '')}",
    ]
    if audit.get("legacy_artifacts"):
        lines.append("发现旧版检测文件:")
        for p in audit["legacy_artifacts"]:
            lines.append(f"  - {p}")
    if audit.get("recommendations"):
        lines.append("建议:")
        for rec in audit["recommendations"]:
            lines.append(f"  • {rec}")
    return "\n".join(lines)


def format_cleanup_report(res: Dict[str, Any]) -> str:
    mode = "DRY-RUN 预览（未改动任何文件）" if res.get("dry_run") else "已执行清理"
    lines = [
        f"=== 旧账号残留环境清理 [{mode}] ===",
        f"命中项目: {res.get('target_count', 0)} 项 | 文件数: {res.get('total_files', 0)} | 合计大小: {res.get('total_human', '0 B')}",
    ]
    for t in res.get("targets", []):
        lines.append(f"  - [{t['category']}] {t['label']} ({t['size_human']}) -> {t['path']}")
    if res.get("backup_dir"):
        lines.append(f"隔离备份目录: {res['backup_dir']}")
    if res.get("failed"):
        lines.append("清理失败项:")
        for f in res["failed"]:
            lines.append(f"  [FAIL] {f['path']}: {f['error']}")
    lines.append(f"说明: {res.get('note', '')}")
    return "\n".join(lines)
