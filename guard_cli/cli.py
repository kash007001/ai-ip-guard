#!/usr/bin/env python3
"""
Unified CLI entrypoint for AI IP Guard v2 automation engine.
Supports dry-run and isolated --state-dir / --output-dir across every subcommand.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from . import __version__
from .backup import BackupManager
from .cleanup import (
    audit_claude_desktop,
    discover_cleanup_targets,
    format_cleanup_report,
    format_privacy_report,
    run_cleanup,
)
from .detect import build_permission_checklist, detect_environment
from .doctor import format_doctor_report, run_doctor
from .mirrors import build_install_plan, probe_mirrors
from .prompts import PROMPTS, get_prompt
from .redact import mask_url, redact_obj, redact_text
from .rules import generate_bundle
from .subscription import (
    evaluate_and_rank_nodes,
    fetch_subscription_url,
    parse_subscription_content,
    scan_local_subscriptions,
    select_node_interactive,
)

DEFAULT_STATE_DIR = Path.home() / ".config" / "ai-ip-guard"


def _emit(data: Any, as_json: bool = False, text_formatter=None) -> None:
    safe_data = redact_obj(data)
    if as_json:
        print(json.dumps(safe_data, indent=2, ensure_ascii=False))
        return
    if text_formatter is not None:
        print(redact_text(text_formatter(safe_data)))
    else:
        print(json.dumps(safe_data, indent=2, ensure_ascii=False))


def _fmt_detect(env: Dict[str, Any]) -> str:
    lines = [
        "=== AI IP Guard 环境与冲突检测 (只读) ===",
        f"系统: {env['os']['system']} ({env['os']['platform']} / {env['os']['machine']})",
        f"Python: {env['python']['version']} ({'OK' if env['python']['ok'] else '需升级 >=3.8'})",
        f"包管理器: {', '.join(k for k, v in env['package_managers'].items() if v) or '未检测到'}",
        "",
        "已检测到的代理软件:",
    ]
    if env["installed_proxies"]:
        for p in env["installed_proxies"]:
            state = "运行中" if p["running"] else "已安装"
            lines.append(f"  - {p['name']} [{state}] {p['path']}")
    else:
        lines.append("  - 未检测到常见代理客户端（可通过 install-plan 获取国内直连安装方案）")

    lines.append("\n防火墙状态:")
    for fw in env["firewalls"]:
        lines.append(f"  - {fw['name']}: {'已安装' if fw['installed'] else '未安装'} ({fw['note']})")

    lines.append("\n已检测到的 AI / 浏览器客户端:")
    if env["ai_clients"]:
        for c in env["ai_clients"]:
            lines.append(f"  - {c['name']}: {c['path']}")
    else:
        lines.append("  - 未检测到常见桌面客户端")

    if env["missing_required"] or env["missing_recommended"]:
        lines.append("\n待补充软件:")
        if env["missing_required"]:
            lines.append(f"  - 必备: {', '.join(env['missing_required'])}")
        if env["missing_recommended"]:
            lines.append(f"  - 推荐: {', '.join(env['missing_recommended'])}")

    conflicts = env["conflicts"]
    lines.append("\n端口占用与冲突检测:")
    if conflicts["occupied_ports"]:
        for op in conflicts["occupied_ports"]:
            lines.append(f"  - 端口 {op['port']} 被占用 ({op['label']})")
    else:
        lines.append("  - 未检测到常用代理端口被占用")
    for w in conflicts["warnings"]:
        lines.append(f"  [{w['severity'].upper()}] {w['message']} 建议: {w['fix']}")
    return "\n".join(lines)


def _fmt_mirrors(report: Dict[str, List[Dict[str, Any]]]) -> str:
    lines = ["=== 中国大陆加速镜像源清单与测速结果 ==="]
    for group in ("github", "homebrew", "pypi"):
        lines.append(f"\n[{group.upper()}]")
        for item in report.get(group, []):
            if item["error"] == "probe_skipped":
                status = "待测速"
            elif item["reachable"]:
                status = f"可用 ({item['latency_ms']}ms)"
            else:
                status = f"不可达 ({item['error']})"
            lines.append(f"  - {item['name']} ({item['id']}): {status} -> {item['url']}")
    return "\n".join(lines)


def _fmt_install_plan(plan: Dict[str, Any]) -> str:
    lines = [
        f"=== 软件安装计划（平台: {plan['platform']}，需用户确认后执行）===",
        f"推荐 GitHub 加速前缀: {plan['preferred_github_mirror_prefix'] or '官方直连'}",
        f"推荐 Homebrew 源: {plan['homebrew_mirror_name']}",
        f"备用 PyPI 源: {plan['pypi_mirror_name']} ({plan['pypi_mirror_url']})",
        "",
    ]
    if not plan["items"]:
        lines.append("  [OK] 所有必备软件已就绪，无需额外安装。")
    for item in plan["items"]:
        req_tag = "必备" if item["required"] else "推荐"
        lines.append(f"  - [{req_tag}] {item['display_name']}: {item['purpose']}")
        if item["package_manager_cmd"]:
            lines.append(f"      包管理器命令: {item['package_manager_cmd']}")
        if item["recommended_mirror_url"]:
            lines.append(f"      首选国内下载: {item['recommended_mirror_url']}")
        if item["official_url"]:
            lines.append(f"      官方发布页面: {item['official_url']}")
        lines.append(f"      系统提示: {item['notes']}")
    lines.append(f"\n说明: {plan['note']}")
    return "\n".join(lines)


def _fmt_subs(result: Dict[str, Any]) -> str:
    lines = [
        "=== VPN 订阅解析与节点安全评分（已脱敏，零凭据泄露）===",
        f"解析总数: {result['total_parsed']} | 安全可用: {result['safe_count']} | 已过滤(高危/提示): {result['filtered_count']}",
    ]
    rec = result.get("recommended")
    if rec:
        lat = f"{rec['latency_ms']:.0f}ms" if rec.get("latency_ms") is not None else "未测速"
        lines.append(f"★ 自动推荐最优节点: [{rec['region']}] {rec['name']} ({rec['protocol']}, {lat}, 分数 {rec['score']})")
    lines.append("\n可用安全节点 (Top 15):")
    for idx, n in enumerate(result.get("safe_nodes", [])[:15], start=1):
        lat = f"{n['latency_ms']:.0f}ms" if n.get("latency_ms") is not None else "未测速"
        lines.append(f"  [{idx:2d}] [{n['region']:7s}] {n['name']} ({n['protocol']}, {n['server_masked']}:{n['port']}, {lat}, 分数 {n['score']})")
    if result.get("filtered_nodes"):
        lines.append("\n已过滤的高危/信息节点 (示例前 10 条):")
        for n in result["filtered_nodes"][:10]:
            lines.append(f"  - [{n['region']}] {n['name']} -> {n['risk_reason']}")
    return "\n".join(lines)


def _fmt_permissions(data: Dict[str, Any]) -> str:
    lines = [f"=== {data['os']} 系统权限与安全弹窗放行清单 ==="]
    for item in data.get("items", []):
        lines.append(f"\n  • {item['title']}")
        lines.append(f"    触发时机: {item['when']}")
        lines.append(f"    处理方式: {item['action']}")
        if item.get("command_hint"):
            lines.append(f"    参考命令: {item['command_hint']}")
    return "\n".join(lines)


def _load_nodes_from_args(args: argparse.Namespace) -> List[Dict[str, Any]]:
    raw_nodes: List[Dict[str, Any]] = []
    if getattr(args, "file", None):
        fpath = Path(args.file).expanduser()
        content = fpath.read_text(encoding="utf-8", errors="ignore")
        raw_nodes.extend(parse_subscription_content(content, source_label=fpath.name))
    if getattr(args, "stdin", False):
        raw_nodes.extend(parse_subscription_content(sys.stdin.read(), source_label="stdin"))
    if getattr(args, "url", None):
        content, err = fetch_subscription_url(args.url)
        if content is None:
            print(f"[WARN] 订阅拉取失败 ({redact_text(err)})", file=sys.stderr)
        else:
            raw_nodes.extend(parse_subscription_content(content, source_label=mask_url(args.url)))
    if not raw_nodes and not getattr(args, "no_system_scan", False):
        roots = [Path(r).expanduser() for r in args.search_root] if getattr(args, "search_root", None) else None
        scanned = scan_local_subscriptions(search_roots=roots)
        raw_nodes.extend(scanned["raw_nodes"])
    elif getattr(args, "search_root", None):
        roots = [Path(r).expanduser() for r in args.search_root]
        scanned = scan_local_subscriptions(search_roots=roots)
        raw_nodes.extend(scanned["raw_nodes"])
    return raw_nodes


def cmd_detect(args: argparse.Namespace) -> int:
    env = detect_environment(probe_host=not args.no_host_probe)
    _emit(env, as_json=args.json, text_formatter=_fmt_detect)
    return 0


def cmd_mirrors(args: argparse.Namespace) -> int:
    report = probe_mirrors(do_probe=not args.no_probe, timeout=args.timeout)
    _emit(report, as_json=args.json, text_formatter=_fmt_mirrors)
    return 0


def cmd_install_plan(args: argparse.Namespace) -> int:
    env = detect_environment(probe_host=not args.no_host_probe)
    if args.packages:
        wanted = [p.strip() for p in args.packages.split(",") if p.strip()]
    else:
        wanted = list(env["missing_required"]) + list(env["missing_recommended"])
    mirror_report = probe_mirrors(do_probe=not args.no_probe)
    plan = build_install_plan(wanted, mirror_report=mirror_report)
    _emit(plan, as_json=args.json, text_formatter=_fmt_install_plan)
    return 0


def cmd_scan_subs(args: argparse.Namespace) -> int:
    raw_nodes = _load_nodes_from_args(args)
    allowed = [c.strip().upper() for c in args.allowed_regions.split(",") if c.strip()] if args.allowed_regions else None
    result = evaluate_and_rank_nodes(raw_nodes, allowed_regions=allowed, do_probe=args.probe)
    if args.interactive and result["safe_nodes"]:
        chosen = select_node_interactive(result["safe_nodes"])
        result["selected_node"] = chosen
    elif args.auto_select and result.get("recommended"):
        result["selected_node"] = result["recommended"]["name"]
    _emit(result, as_json=args.json, text_formatter=_fmt_subs)
    return 0


def cmd_configure(args: argparse.Namespace) -> int:
    state_dir = Path(args.state_dir).expanduser().resolve()
    output_dir = Path(args.output_dir).expanduser().resolve() if args.output_dir else state_dir

    # 1. Detect environment safely
    env = detect_environment(probe_host=not args.no_host_probe)

    # 2. Parse subscriptions (only from explicit inputs/search roots when --no-system-scan is set)
    raw_nodes = _load_nodes_from_args(args)
    allowed_regions = [c.strip().upper() for c in args.allowed_regions.split(",") if c.strip()] if args.allowed_regions else None
    sub_result = evaluate_and_rank_nodes(raw_nodes, allowed_regions=allowed_regions, do_probe=args.probe)

    selected_node = ""
    if args.node:
        selected_node = args.node.strip()
    elif args.interactive and sub_result["safe_nodes"]:
        selected_node = select_node_interactive(sub_result["safe_nodes"]) or ""
    elif sub_result.get("recommended"):
        selected_node = sub_result["recommended"]["name"]

    safe_names = [n["name"] for n in sub_result["safe_nodes"]]
    clients = [c.strip().lower() for c in args.clients.split(",") if c.strip()]
    allowed_countries = allowed_regions or ["KR", "JP", "US", "SG"]

    # 3. Build config & anti-leak bundle
    planned = generate_bundle(
        output_dir=output_dir,
        state_dir=state_dir,
        proxy_mode=args.proxy_mode,
        api_url=args.api_url,
        unix_socket=args.unix_socket,
        proxy_port=args.proxy_port,
        proxy_group=args.proxy_group,
        selected_node=selected_node,
        safe_node_names=safe_names,
        allowed_countries=allowed_countries,
        clients=clients,
        require_tun=not args.no_require_tun,
        enable_exit_ip=not args.no_exit_ip,
    )

    # 4. Apply with backup + auto-rollback (or dry-run preview)
    bm = BackupManager(state_dir)

    def _verify_written_config() -> bool:
        cfg_file = output_dir / "config.json"
        if not cfg_file.exists():
            return False
        data = json.loads(cfg_file.read_text(encoding="utf-8"))
        return isinstance(data, dict) and bool(data.get("checks"))

    apply_res = bm.apply_with_auto_rollback(
        planned_writes=planned,
        reason="configure",
        verify_fn=(_verify_written_config if not args.dry_run else None),
        dry_run=args.dry_run,
    )

    # 5. Run closed-loop doctor verification
    doctor_res = run_doctor(
        config_path=output_dir / "config.json",
        state_dir=state_dir,
        rules_dir=output_dir,
        dry_run=True if args.dry_run else args.no_host_probe,
    )

    summary = {
        "ok": bool(apply_res["ok"]),
        "dry_run": args.dry_run,
        "os": env["os"]["system"],
        "selected_node": selected_node,
        "safe_nodes_count": sub_result["safe_count"],
        "filtered_nodes_count": sub_result["filtered_count"],
        "backup_id": apply_res.get("backup_id", ""),
        "rolled_back": apply_res.get("rolled_back", False),
        "written_files": apply_res.get("written", []),
        "conflicts_warnings": env["conflicts"]["warnings"],
        "doctor": doctor_res,
    }

    def _fmt(s: Dict[str, Any]) -> str:
        mode_tag = "DRY-RUN 演练（未写入真实文件）" if s["dry_run"] else "已写入并完成自动备份"
        lines = [
            f"=== AI IP Guard 一键编排结果 [{mode_tag}] ===",
            f"平台: {s['os']} | 选定出口节点: {s['selected_node'] or '未指定（将在覆写中自动筛选安全节点）'}",
            f"订阅统计: 可用安全节点 {s['safe_nodes_count']} 个 | 已隔离高危/提示节点 {s['filtered_nodes_count']} 个",
        ]
        if s["backup_id"]:
            lines.append(f"时间戳备份 ID: {s['backup_id']}（可随时执行 rollback --backup-id {s['backup_id']} 还原）")
        lines.append("涉及文件:")
        for fp in s["written_files"]:
            lines.append(f"  - {fp}")
        if s["conflicts_warnings"]:
            lines.append("冲突提醒:")
            for w in s["conflicts_warnings"]:
                lines.append(f"  [WARN] {w['message']}")
        lines.append("\n" + format_doctor_report(s["doctor"]))
        return "\n".join(lines)

    _emit(summary, as_json=args.json, text_formatter=_fmt)
    return 0 if summary["ok"] else 1


def cmd_doctor(args: argparse.Namespace) -> int:
    state_dir = Path(args.state_dir).expanduser().resolve()
    config_path = Path(args.config).expanduser().resolve() if args.config else state_dir / "config.json"
    rules_dir = Path(args.rules_dir).expanduser().resolve() if args.rules_dir else config_path.parent
    report = run_doctor(config_path=config_path, state_dir=state_dir, rules_dir=rules_dir, dry_run=args.dry_run)
    _emit(report, as_json=args.json, text_formatter=format_doctor_report)
    return 0 if report["overall"] != "FAIL" else 1


def cmd_backups(args: argparse.Namespace) -> int:
    bm = BackupManager(Path(args.state_dir).expanduser().resolve())
    items = bm.list_backups()
    _emit(
        {"count": len(items), "backups": items},
        as_json=args.json,
        text_formatter=lambda d: (
            "暂无历史备份。"
            if not d["backups"]
            else "=== 历史备份列表 ===\n"
            + "\n".join(
                f"  - {b['backup_id']} | {b['created_at']} | 原因: {b['reason']} | 文件数: {len(b['files'])}"
                for b in d["backups"]
            )
        ),
    )
    return 0


def cmd_rollback(args: argparse.Namespace) -> int:
    bm = BackupManager(Path(args.state_dir).expanduser().resolve())
    res = bm.rollback(backup_id=args.backup_id, dry_run=args.dry_run)
    _emit(
        res,
        as_json=args.json,
        text_formatter=lambda r: (
            f"[FAIL] 回滚失败: {r.get('error')}"
            if not r["ok"]
            else f"[OK] {'[DRY-RUN] ' if r['dry_run'] else ''}已回滚至备份 {r['backup_id']} (还原 {len(r['restored'])} 个，清理新增 {len(r['removed'])} 个)"
        ),
    )
    return 0 if res["ok"] else 1


def cmd_permissions(args: argparse.Namespace) -> int:
    os_key = args.os_name or sys.platform
    data = build_permission_checklist(os_key)
    _emit(data, as_json=args.json, text_formatter=_fmt_permissions)
    return 0


def cmd_export_prompt(args: argparse.Namespace) -> int:
    print(get_prompt(args.client))
    return 0


def cmd_privacy_check(args: argparse.Namespace) -> int:
    search_paths = [Path(p).expanduser() for p in args.app_path] if args.app_path else None
    report = audit_claude_desktop(search_paths=search_paths)
    _emit(report, as_json=args.json, text_formatter=format_privacy_report)
    return 0 if report["status"] != "FAIL" else 1


def cmd_cleanup(args: argparse.Namespace) -> int:
    state_dir = Path(args.state_dir).expanduser().resolve()
    home_dir = Path(args.home_dir).expanduser().resolve() if args.home_dir else None
    targets = discover_cleanup_targets(
        os_name=(args.os_name or None),
        home_dir=home_dir,
        include_cli_session=args.include_cli_session,
    )
    dry_run = not args.apply
    res = run_cleanup(
        targets,
        state_dir=state_dir,
        dry_run=dry_run,
        backup_first=not args.no_backup,
    )
    _emit(res, as_json=args.json, text_formatter=format_cleanup_report)
    return 0 if res["ok"] else 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ai-ip-guard-ctl",
        description=f"AI IP Guard v{__version__} — 自动化环境检测、国内镜像、订阅选线、防漏配置、备份回滚与体检引擎",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_detect = sub.add_parser("detect", help="只读检测操作系统、代理客户端、防火墙、端口与冲突")
    p_detect.add_argument("--no-host-probe", action="store_true", help="跳过本机端口/进程实时探测")
    p_detect.add_argument("--json", action="store_true")
    p_detect.set_defaults(func=cmd_detect)

    p_mirrors = sub.add_parser("mirrors", help="中国大陆镜像池测速择优（GitHub/Homebrew/PyPI）")
    p_mirrors.add_argument("--no-probe", action="store_true", help="离线列出镜像顺序，不发起网络探测")
    p_mirrors.add_argument("--timeout", type=float, default=2.5)
    p_mirrors.add_argument("--json", action="store_true")
    p_mirrors.set_defaults(func=cmd_mirrors)

    p_plan = sub.add_parser("install-plan", help="生成待确认的软件安装清单（国内镜像优先 + 官方回退）")
    p_plan.add_argument("--packages", default="", help="逗号分隔软件 ID（如 clash-verge-rev,lulu）")
    p_plan.add_argument("--no-probe", action="store_true")
    p_plan.add_argument("--no-host-probe", action="store_true")
    p_plan.add_argument("--json", action="store_true")
    p_plan.set_defaults(func=cmd_install_plan)

    p_subs = sub.add_parser("scan-subs", help="扫描/解析 VPN 订阅，过滤高危节点并按安全地区排序")
    p_subs.add_argument("--file", default="", help="本地订阅文件路径（YAML/Base64/URI）")
    p_subs.add_argument("--url", default="", help="HTTPS 订阅链接（不会在输出或日志中回显）")
    p_subs.add_argument("--stdin", action="store_true", help="从标准输入读取订阅内容")
    p_subs.add_argument("--search-root", action="append", default=[], help="自定义扫描目录（可多次指定）")
    p_subs.add_argument("--no-system-scan", action="store_true", help="禁止扫描默认系统代理目录")
    p_subs.add_argument("--allowed-regions", default="", help="可选限定安全地区代码，如 KR,JP,US,SG")
    p_subs.add_argument("--probe", action="store_true", help="对节点服务器执行 TCP 连通性/延迟测速")
    p_subs.add_argument("--auto-select", action="store_true")
    p_subs.add_argument("--interactive", action="store_true")
    p_subs.add_argument("--json", action="store_true")
    p_subs.set_defaults(func=cmd_scan_subs)

    p_cfg = sub.add_parser("configure", help="端到端配置生成（备份 → 写入防漏规则/看门狗 → 体检 → 失败自动回滚）")
    p_cfg.add_argument("--state-dir", default=str(DEFAULT_STATE_DIR))
    p_cfg.add_argument("--output-dir", default="", help="默认同 --state-dir")
    p_cfg.add_argument("--file", default="", help="本地订阅文件路径")
    p_cfg.add_argument("--url", default="", help="订阅链接（零回显）")
    p_cfg.add_argument("--stdin", action="store_true")
    p_cfg.add_argument("--search-root", action="append", default=[])
    p_cfg.add_argument("--no-system-scan", action="store_true")
    p_cfg.add_argument("--no-host-probe", action="store_true")
    p_cfg.add_argument("--allowed-regions", default="KR,JP,US,SG")
    p_cfg.add_argument("--node", default="", help="手动指定最终出口节点名")
    p_cfg.add_argument("--auto-select", action="store_true", help="自动选择评分最高的干净节点")
    p_cfg.add_argument("--interactive", action="store_true", help="交互式选择最终出口节点")
    p_cfg.add_argument("--probe", action="store_true")
    p_cfg.add_argument("--proxy-mode", choices=["clash_api", "proxy_port", "tun_interface"], default="clash_api")
    p_cfg.add_argument("--api-url", default="http://127.0.0.1:9097")
    p_cfg.add_argument("--unix-socket", default="")
    p_cfg.add_argument("--proxy-port", type=int, default=7897)
    p_cfg.add_argument("--proxy-group", default="AI-Guard")
    p_cfg.add_argument("--clients", default="claude,cursor,chrome,firefox")
    p_cfg.add_argument("--no-require-tun", action="store_true")
    p_cfg.add_argument("--no-exit-ip", action="store_true")
    p_cfg.add_argument("--dry-run", action="store_true", help="演练模式：不写入任何文件")
    p_cfg.add_argument("--json", action="store_true")
    p_cfg.set_defaults(func=cmd_configure)

    p_doc = sub.add_parser("doctor", help="闭环体检（出口 IP / DNS / WebRTC / QUIC / 看门狗状态机自检 / 备份状态）")
    p_doc.add_argument("--state-dir", default=str(DEFAULT_STATE_DIR))
    p_doc.add_argument("-c", "--config", default="")
    p_doc.add_argument("--rules-dir", default="")
    p_doc.add_argument("--dry-run", action="store_true")
    p_doc.add_argument("--json", action="store_true")
    p_doc.set_defaults(func=cmd_doctor)

    p_bk = sub.add_parser("backups", help="查看所有时间戳备份")
    p_bk.add_argument("--state-dir", default=str(DEFAULT_STATE_DIR))
    p_bk.add_argument("--json", action="store_true")
    p_bk.set_defaults(func=cmd_backups)

    p_rb = sub.add_parser("rollback", help="一键回滚至最新或指定备份")
    p_rb.add_argument("--state-dir", default=str(DEFAULT_STATE_DIR))
    p_rb.add_argument("--backup-id", default="latest")
    p_rb.add_argument("--dry-run", action="store_true")
    p_rb.add_argument("--json", action="store_true")
    p_rb.set_defaults(func=cmd_rollback)

    p_perm = sub.add_parser("permissions", help="输出 macOS / Windows 系统权限与安全弹窗放行指南")
    p_perm.add_argument("--os", dest="os_name", choices=["darwin", "win32", "linux"], default="")
    p_perm.add_argument("--json", action="store_true")
    p_perm.set_defaults(func=cmd_permissions)

    p_exp = sub.add_parser("export-prompt", help="导出各 AI 客户端专属触发提示词/系统指令")
    p_exp.add_argument("client", choices=sorted(PROMPTS.keys()))
    p_exp.set_defaults(func=cmd_export_prompt)

    p_priv = sub.add_parser("privacy-check", help="只读检查 Claude 桌面版版本与旧版检测模块 (umber-finch.bin)")
    p_priv.add_argument("--app-path", action="append", default=[], help="可选指定自定义 Claude 安装路径")
    p_priv.add_argument("--json", action="store_true")
    p_priv.set_defaults(func=cmd_privacy_check)

    p_clean = sub.add_parser("cleanup", help="安全清理旧封号残留缓存/登录态/隔离浏览器（默认 dry-run 预览）")
    p_clean.add_argument("--state-dir", default=str(DEFAULT_STATE_DIR))
    p_clean.add_argument("--home-dir", default="", help="可选覆盖扫描用户主目录（用于测试或自定义目录）")
    p_clean.add_argument("--os", dest="os_name", choices=["darwin", "win32", "linux"], default="")
    p_clean.add_argument("--include-cli-session", action="store_true", help="同时清理 ~/.claude.json 旧登录会话")
    p_clean.add_argument("--apply", action="store_true", help="正式执行清理（不加此参数仅做 dry-run 预览）")
    p_clean.add_argument("--no-backup", action="store_true", help="直接删除而不先移入隔离备份目录")
    p_clean.add_argument("--json", action="store_true")
    p_clean.set_defaults(func=cmd_cleanup)

    return parser


def main(argv: Optional[Sequence[str]] = None) -> int:
    # Ensure UTF-8 output on Windows consoles to avoid UnicodeEncodeError with CJK/emoji node names.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))


if __name__ == "__main__":
    raise SystemExit(main())
