"""
Closed-loop health checker (Doctor / Verify).
Verifies config integrity, proxy connectivity, exit IP consistency, DNS anti-leak config,
WebRTC/QUIC blocking rules, backup readiness, and runs an in-memory mock watchdog self-test
("timeout -> freeze -> recover -> unfreeze" and "fail -> instant kill") with zero host risk.
"""

from __future__ import annotations

import io
import json
import os
import sys
import tempfile
import urllib.request
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from .backup import BackupManager
from .cleanup import audit_claude_desktop
from .redact import redact_obj, redact_text

# Import core engine safely from repo root.
_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))
import ai_ip_guard as core_guard  # noqa: E402


class _MockController(core_guard.ProcessController):
    def __init__(self) -> None:
        super().__init__({}, dry_run=True)
        self.events: List[str] = []

    def list_matching_pids(self) -> List[int]:
        return [999991, 999992]

    def freeze(self, pids: Sequence[int]) -> List[int]:
        self.events.append("freeze")
        return list(pids)

    def unfreeze(self, pids: Sequence[int]) -> List[int]:
        self.events.append("unfreeze")
        return list(pids)

    def kill(self, pids: Sequence[int]) -> List[int]:
        self.events.append("kill")
        return list(pids)


def run_watchdog_self_test() -> Dict[str, Any]:
    """Verify freeze -> confirm -> kill state machine completely in memory (silent)."""
    with tempfile.TemporaryDirectory() as tmp, redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
        logger = core_guard.GuardLogger(Path(tmp) / "selftest.log", verbose=False)
        # Scenario A: 2 timeouts freeze -> recovery unfreezes
        seq_a = iter(
            [
                core_guard.CheckResult("mock", "timeout", "t1", "timeout"),
                core_guard.CheckResult("mock", "timeout", "t2", "timeout"),
                core_guard.CheckResult("mock", "ok", "ok", "0"),
            ]
        )
        ctrl_a = _MockController()
        eng_a = core_guard.IPGuardEngine(
            config={"max_consecutive_timeouts": 3, "freeze_on_timeout": True, "checks": {"proxy_port": {"enabled": True}}},
            controller=ctrl_a,
            logger=logger,
            check_runners={"proxy_port": lambda _: next(seq_a)},
        )
        actions_a = [eng_a.step(), eng_a.step(), eng_a.step()]

        # Scenario B: 3 consecutive timeouts -> kill
        seq_b = iter([core_guard.CheckResult("mock", "timeout", f"t{i}", "timeout") for i in range(3)])
        ctrl_b = _MockController()
        eng_b = core_guard.IPGuardEngine(
            config={"max_consecutive_timeouts": 3, "freeze_on_timeout": True, "checks": {"proxy_port": {"enabled": True}}},
            controller=ctrl_b,
            logger=logger,
            check_runners={"proxy_port": lambda _: next(seq_b)},
        )
        actions_b = [eng_b.step(), eng_b.step(), eng_b.step()]

        # Scenario C: definite fail -> instant kill
        ctrl_c = _MockController()
        eng_c = core_guard.IPGuardEngine(
            config={"max_consecutive_timeouts": 3, "freeze_on_timeout": True, "checks": {"proxy_port": {"enabled": True}}},
            controller=ctrl_c,
            logger=logger,
            check_runners={"proxy_port": lambda _: core_guard.CheckResult("mock", "fail", "direct", "forbidden_node")},
        )
        action_c = eng_c.step()

    ok = (
        actions_a == ["frozen", "frozen", "unfrozen"]
        and ctrl_a.events == ["freeze", "freeze", "unfreeze"]
        and actions_b == ["frozen", "frozen", "killed"]
        and ctrl_b.events == ["freeze", "freeze", "kill"]
        and action_c == "killed"
        and ctrl_c.events == ["kill"]
    )
    return {
        "name": "watchdog_state_machine",
        "status": "PASS" if ok else "FAIL",
        "detail": (
            "看门狗状态机自检通过：超时先冻结、恢复自动解冻、连续 3 次超时熔断、明确断线 0 秒强杀。"
            if ok
            else f"异常状态序列: A={actions_a}, B={actions_b}, C={action_c}"
        ),
    }


def _check_ip_echo_consistency(
    cfg: Dict[str, Any],
    fetch_fn: Optional[Callable[[str, str, float], Tuple[str, str]]] = None,
) -> Dict[str, Any]:
    """Compare exit country across two endpoints (if enabled & live)."""
    exit_cfg = cfg.get("checks", {}).get("exit_ip", {})
    if not exit_cfg.get("enabled"):
        return {
            "name": "exit_ip_consistency",
            "status": "SKIP",
            "detail": "exit_ip 检查未开启（建议在 config.json 开启以防止节点漂移）。",
        }

    proxy_url = str(exit_cfg.get("proxy_url") or "")
    timeout = float(exit_cfg.get("timeout_seconds", 3.0))
    allowed = {c.upper() for c in exit_cfg.get("allowed_countries", []) if c}
    forbidden = {c.upper() for c in exit_cfg.get("forbidden_countries", []) if c}

    def _default_fetch(url: str, p_url: str, to: float) -> Tuple[str, str]:
        handlers = [urllib.request.ProxyHandler({"http": p_url, "https": p_url})] if p_url else []
        opener = urllib.request.build_opener(*handlers)
        req = urllib.request.Request(url, headers={"User-Agent": "ai-ip-guard-doctor/2.0"})
        with opener.open(req, timeout=to) as resp:
            return resp.read().decode("utf-8", errors="replace"), ""

    fetcher = fetch_fn or _default_fetch
    endpoints = [
        ("primary", str(exit_cfg.get("url", "https://api.country.is"))),
        ("secondary", str(exit_cfg.get("secondary_url", "https://www.cloudflare.com/cdn-cgi/trace"))),
    ]
    countries: Dict[str, str] = {}
    errors: List[str] = []

    for label, url in endpoints:
        try:
            body, err = fetcher(url, proxy_url, timeout)
            if err:
                errors.append(f"{label}:{err}")
                continue
            country = ""
            if body.strip().startswith("{"):
                data = json.loads(body)
                country = str(data.get(exit_cfg.get("country_field", "country"), "")).strip().upper()
            else:
                for line in body.splitlines():
                    if line.startswith("loc="):
                        country = line.split("=", 1)[1].strip().upper()
                        break
            if country:
                countries[label] = country
            else:
                errors.append(f"{label}:empty_country")
        except Exception as exc:
            errors.append(f"{label}:{type(exc).__name__}")

    if not countries:
        return {
            "name": "exit_ip_consistency",
            "status": "WARN",
            "detail": f"未能获取到出口国家（可能当前离线或代理未启动）：{', '.join(errors)}",
        }
    vals = set(countries.values())
    if any(c in forbidden for c in vals):
        return {
            "name": "exit_ip_consistency",
            "status": "FAIL",
            "detail": f"检测到高危出口地区：{countries}（禁止列表：{sorted(forbidden)}）",
        }
    if allowed and any(c not in allowed for c in vals):
        return {
            "name": "exit_ip_consistency",
            "status": "FAIL",
            "detail": f"出口地区不在允许列表中：{countries}（允许：{sorted(allowed)}）",
        }
    if len(vals) > 1:
        return {
            "name": "exit_ip_consistency",
            "status": "WARN",
            "detail": f"两个 IP-echo 端点返回的国家不一致：{countries}，请排查分流规则。",
        }
    only = next(iter(vals))
    return {
        "name": "exit_ip_consistency",
        "status": "PASS",
        "detail": f"出口国家一致且安全：{only}（已核验端点：{', '.join(countries.keys())}）",
    }


def _check_rules_bundle(rules_dir: Path) -> List[Dict[str, Any]]:
    results: List[Dict[str, Any]] = []
    override_path = rules_dir / "clash-override.js"
    if override_path.exists():
        text = override_path.read_text(encoding="utf-8", errors="ignore")
        has_quic = "DST-PORT,443" in text and "UDP" in text and "REJECT" in text
        has_stun = "DST-PORT,3478" in text or "DST-PORT,19302" in text
        has_dns = "fake-ip" in text and "ipv6: false" in text
        has_no_direct = '"DIRECT"' not in text and ",DIRECT" not in text
        status = "PASS" if (has_quic and has_stun and has_dns and has_no_direct) else "WARN"
        results.append(
            {
                "name": "clash_antileak_rules",
                "status": status,
                "detail": (
                    f"QUIC阻断={'是' if has_quic else '否'} | "
                    f"WebRTC/STUN阻断={'是' if has_stun else '否'} | "
                    f"DNS防泄露+禁IPv6={'是' if has_dns else '否'} | "
                    f"策略组无DIRECT={'是' if has_no_direct else '否'}"
                ),
            }
        )
    else:
        results.append(
            {
                "name": "clash_antileak_rules",
                "status": "SKIP",
                "detail": f"未在 {rules_dir} 找到 clash-override.js（可先运行 configure 生成）。",
            }
        )

    ff_path = rules_dir / "firefox-ai-user.js"
    if ff_path.exists():
        ff_text = ff_path.read_text(encoding="utf-8", errors="ignore")
        ok = (
            'media.peerconnection.enabled", false' in ff_text
            and 'network.http.http3.enable", false' in ff_text
            and 'network.trr.mode", 5' in ff_text
        )
        results.append(
            {
                "name": "firefox_browser_lock",
                "status": "PASS" if ok else "WARN",
                "detail": "Firefox user.js 已禁用 WebRTC / QUIC / DoH 旁路。" if ok else "Firefox user.js 缺少部分防漏参数。",
            }
        )

    chrome_flags_path = rules_dir / "chromium-flags.txt"
    if chrome_flags_path.exists():
        c_text = chrome_flags_path.read_text(encoding="utf-8", errors="ignore")
        ok = "disable_non_proxied_udp" in c_text and "--disable-quic" in c_text
        results.append(
            {
                "name": "chromium_browser_lock",
                "status": "PASS" if ok else "WARN",
                "detail": "Chromium 启动参数已禁用非代理 WebRTC UDP 与 QUIC。" if ok else "Chromium 启动参数缺少 WebRTC/QUIC 锁定。",
            }
        )
    return results


def run_doctor(
    *,
    config_path: Path,
    state_dir: Path,
    rules_dir: Optional[Path] = None,
    dry_run: bool = False,
    ip_fetch_fn: Optional[Callable[[str, str, float], Tuple[str, str]]] = None,
    claude_app_paths: Optional[Sequence[Path]] = None,
) -> Dict[str, Any]:
    """Run closed-loop Doctor report and return structured summary (all redacted)."""
    checks: List[Dict[str, Any]] = []
    cfg: Optional[Dict[str, Any]] = None

    # 1. Config check
    if config_path.exists():
        try:
            cfg = core_guard.load_config(config_path)
            checks.append(
                {
                    "name": "config_file",
                    "status": "PASS",
                    "detail": f"配置有效：{config_path.name}（已开启看门狗超时冻结={bool(cfg.get('freeze_on_timeout', True))}）",
                }
            )
        except Exception as exc:
            checks.append(
                {
                    "name": "config_file",
                    "status": "FAIL",
                    "detail": f"配置解析失败：{redact_text(str(exc))}",
                }
            )
    else:
        checks.append(
            {
                "name": "config_file",
                "status": "WARN",
                "detail": f"尚未生成配置文件：{config_path}",
            }
        )

    # 2. Live proxy / adapter check (skipped in dry-run)
    if cfg is not None:
        if dry_run:
            checks.append(
                {
                    "name": "proxy_live_check",
                    "status": "SKIP",
                    "detail": "dry-run 模式跳过实时代理连通性探测。",
                }
            )
        else:
            ctrl = core_guard.ProcessController(cfg.get("targets", {}), dry_run=True)
            logger = core_guard.GuardLogger(state_dir / "doctor.log", verbose=False)
            eng = core_guard.IPGuardEngine(config=cfg, controller=ctrl, logger=logger)
            res = eng.run_checks()
            checks.append(
                {
                    "name": "proxy_live_check",
                    "status": "PASS" if res.status == "ok" else "FAIL",
                    "detail": f"adapter={res.adapter}, status={res.status}, reason={redact_text(res.reason)}",
                }
            )

        # 3. IP-echo consistency check
        if dry_run and ip_fetch_fn is None:
            checks.append(
                {
                    "name": "exit_ip_consistency",
                    "status": "SKIP",
                    "detail": "dry-run 模式跳过外部 IP-echo 探测。",
                }
            )
        else:
            checks.append(_check_ip_echo_consistency(cfg, fetch_fn=ip_fetch_fn))

    # 4. Anti-leak rules check
    target_rules_dir = rules_dir or config_path.parent
    checks.extend(_check_rules_bundle(target_rules_dir))

    # 5. Claude Desktop privacy check (read-only: version + legacy scanner binary)
    checks.append(audit_claude_desktop(search_paths=claude_app_paths))

    # 6. Watchdog self-test ("freeze -> confirm -> kill")
    checks.append(run_watchdog_self_test())

    # 6. Backup readiness check
    bm = BackupManager(state_dir)
    backups = bm.list_backups()
    checks.append(
        {
            "name": "backup_readiness",
            "status": "PASS" if backups else "WARN",
            "detail": (
                f"已检测到 {len(backups)} 份历史备份，最新备份 ID: {backups[0]['backup_id']}（可随时 rollback）。"
                if backups
                else "当前尚无备份记录；首次 apply 时会自动创建时间戳备份。"
            ),
        }
    )

    fail_count = sum(1 for c in checks if c["status"] == "FAIL")
    warn_count = sum(1 for c in checks if c["status"] == "WARN")
    pass_count = sum(1 for c in checks if c["status"] == "PASS")
    overall = "FAIL" if fail_count > 0 else ("WARN" if warn_count > 0 else "PASS")

    report = {
        "overall": overall,
        "summary": {"pass": pass_count, "warn": warn_count, "fail": fail_count},
        "checks": checks,
    }
    return redact_obj(report)


def format_doctor_report(report: Dict[str, Any]) -> str:
    icon_map = {"PASS": "[PASS]", "WARN": "[WARN]", "FAIL": "[FAIL]", "SKIP": "[SKIP]"}
    lines = [
        "=== AI IP Guard 闭环体检报告 (Doctor) ===",
        f"总评: {report['overall']}  (PASS={report['summary']['pass']}, WARN={report['summary']['warn']}, FAIL={report['summary']['fail']})",
        "",
    ]
    for item in report["checks"]:
        badge = icon_map.get(item["status"], "[INFO]")
        lines.append(f"  {badge} {item['name']}: {item['detail']}")
    return "\n".join(lines)
