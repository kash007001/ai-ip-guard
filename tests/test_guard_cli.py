#!/usr/bin/env python3
"""
Comprehensive unit & mock integration tests for AI IP Guard v2 CLI & Skill package.
Strictly isolated: uses synthetic fixtures and temporary directories only; never touches
real user configs, running proxies, firewalls, or processes.
"""

from __future__ import annotations

import base64
import io
import json
import subprocess
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from guard_cli import backup, cleanup, cli, detect, doctor, mirrors, prompts, redact, rules, subscription  # noqa: E402

SAMPLE_CLASH_YAML = """
mixed-port: 7897
proxies:
  - {name: "剩余流量: 99GB", type: vless, server: info.example.com, port: 443, uuid: 123e4567-e89b-12d3-a456-426614174000}
  - {name: "🇭🇰 香港 HK-IEPL-01", type: trojan, server: hk1.example.com, port: 443, password: super-secret-password}
  - {name: "🇲🇴 澳门 MO-01", type: ss, server: mo1.example.com, port: 8388, password: secret-mo-password}
  - {name: "🇷🇺 俄罗斯 RU-Moscow", type: trojan, server: ru1.example.com, port: 443, password: secret-ru-password}
  - {name: "🇧🇾 白俄罗斯 BY-01", type: trojan, server: by1.example.com, port: 443, password: secret-by-password}
  - {name: "🇨🇳 中国 CN-Direct", type: ss, server: cn1.example.com, port: 8388, password: secret-cn-password}
  - name: "🇰🇷 韩国 KR-家宽-01"
    type: vless
    server: kr-home.example.com
    port: 443
    uuid: 999e4567-e89b-12d3-a456-426614174999
  - name: "🇯🇵 日本 JP-Tokyo-02"
    type: trojan
    server: jp2.example.com
    port: 443
    password: secret-jp-password
  - {name: "🇺🇸 美国 US-LA-03", type: vmess, server: us3.example.com, port: 443, uuid: 555e4567-e89b-12d3-a456-426614174555}
  - {name: "🇸🇬 新加坡 SG-04", type: hysteria2, server: sg4.example.com, port: 443, password: secret-sg-password}
  - {name: "🇩🇪 德国 DE-Frankfurt", type: trojan, server: de1.example.com, port: 443, password: secret-de-password}
"""


class TestRedact(unittest.TestCase):
    def test_masks_subscription_urls_tokens_and_secrets(self) -> None:
        raw_sub = "https://airport.example.com/api/v1/client/subscribe?token=abcd1234secret&flag=clash"
        masked = redact.mask_url(raw_sub)
        self.assertNotIn("abcd1234secret", masked)
        self.assertIn("REDACTED", masked)

        text = (
            f"sub={raw_sub}\n"
            "Authorization: Bearer eyJhbGciOiJIUzI1NiJ9.secret\n"
            "vless://123e4567-e89b-12d3-a456-426614174000@1.2.3.4:443#KR\n"
            "password=myPlainPassword\n"
            "doc=https://github.com/kash007001/ai-ip-guard"
        )
        cleaned = redact.redact_text(text)
        self.assertNotIn("abcd1234secret", cleaned)
        self.assertNotIn("eyJhbGciOiJIUzI1NiJ9.secret", cleaned)
        self.assertNotIn("123e4567-e89b-12d3-a456-426614174000", cleaned)
        self.assertNotIn("myPlainPassword", cleaned)
        self.assertIn("https://github.com/kash007001/ai-ip-guard", cleaned)

    def test_redact_obj_drops_sensitive_keys(self) -> None:
        payload = {
            "secret": "top-secret",
            "password": "pw",
            "subscription_url": "https://example.com/sub/abcdef1234567890?token=xyz",
            "safe": "hello",
        }
        cleaned = redact.redact_obj(payload)
        self.assertEqual(cleaned["secret"], "<REDACTED>")
        self.assertEqual(cleaned["password"], "<REDACTED>")
        self.assertNotIn("xyz", cleaned["subscription_url"])
        self.assertEqual(cleaned["safe"], "hello")


class TestMirrorsAndInstallPlan(unittest.TestCase):
    def test_expand_github_url(self) -> None:
        orig = "https://github.com/clash-verge-rev/clash-verge-rev/releases/download/v2.2.3/Clash.Verge.dmg"
        expanded = mirrors.expand_github_url(orig, "https://ghfast.top/")
        self.assertEqual(expanded, "https://ghfast.top/" + orig)
        # Non-github URL untouched
        self.assertEqual(
            mirrors.expand_github_url("https://mirrors.huaweicloud.com/python/x.exe", "https://ghfast.top/"),
            "https://mirrors.huaweicloud.com/python/x.exe",
        )

    def test_probe_mirrors_ranks_fastest_reachable(self) -> None:
        fake_lat = {
            "https://ghfast.top/": (True, 180.0, ""),
            "https://ghproxy.net/": (True, 45.0, ""),
            "https://gh-proxy.com/": (False, None, "TimeoutError"),
            "https://github.com/": (False, None, "TimeoutError"),
        }
        report = mirrors.probe_mirrors(
            do_probe=True,
            probe_fn=lambda url, _t: fake_lat.get(url, (True, 100.0, "")),
        )
        self.assertEqual(report["github"][0]["id"], "ghproxy_net")
        self.assertEqual(mirrors.select_best_github_prefix(report), "https://ghproxy.net/")

    def test_install_plan_for_macos_and_windows(self) -> None:
        mac_plan = mirrors.build_install_plan(["clash-verge-rev", "lulu"], os_name="Darwin", machine="arm64")
        self.assertEqual(mac_plan["platform"], "macos_arm64")
        self.assertTrue(mac_plan["confirm_required"])
        self.assertEqual(len(mac_plan["items"]), 2)
        self.assertIn("ghfast.top", mac_plan["items"][0]["recommended_mirror_url"])
        self.assertIn("xattr", mac_plan["items"][0]["notes"])

        win_plan = mirrors.build_install_plan(["clash-verge-rev", "python3"], os_name="Windows", machine="AMD64")
        self.assertEqual(win_plan["platform"], "windows_x86_64")
        self.assertIn("winget", win_plan["items"][0]["package_manager_cmd"])
        self.assertIn("SmartScreen", win_plan["items"][0]["notes"])

    def test_download_dry_run_has_no_side_effects(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            dest = Path(tmp) / "test.dmg"
            res = mirrors.download_with_fallback(
                ["https://ghfast.top/https://github.com/a/b/c.dmg", "https://github.com/a/b/c.dmg"],
                dest,
                dry_run=True,
            )
            self.assertTrue(res["ok"])
            self.assertTrue(res["dry_run"])
            self.assertFalse(dest.exists())


class TestDetectAndConflicts(unittest.TestCase):
    def test_detect_missing_and_conflicts(self) -> None:
        env_missing = detect.detect_environment(
            os_name="darwin",
            machine="arm64",
            path_exists=lambda _p: False,
            which_fn=lambda cmd: "/opt/homebrew/bin/brew" if cmd == "brew" else None,
            port_checker=lambda _h, _p: False,
            process_lines=[],
            probe_host=False,
        )
        self.assertIn("clash-verge-rev", env_missing["missing_required"])
        self.assertIn("lulu", env_missing["missing_recommended"])

        env = detect.detect_environment(
            os_name="darwin",
            machine="arm64",
            path_exists=lambda _p: False,
            which_fn=lambda cmd: "/opt/homebrew/bin/brew" if cmd == "brew" else None,
            port_checker=lambda _h, p: p in (7890, 7897),
            process_lines=["clash-verge", "sing-box"],
            system_proxy_enabled=True,
            tun_active=True,
            probe_host=False,
        )
        self.assertNotIn("clash-verge-rev", env["missing_required"])
        self.assertIn("lulu", env["missing_recommended"])
        codes = {w["code"] for w in env["conflicts"]["warnings"]}
        self.assertIn("multi_proxy_coexistence", codes)
        self.assertIn("clash_port_overlap", codes)
        self.assertIn("system_proxy_and_tun_both_on", codes)

    def test_detect_windows_permissions_checklist(self) -> None:
        perms = detect.build_permission_checklist("win32")
        ids = {item["id"] for item in perms["items"]}
        self.assertTrue({"uac", "execution_policy", "defender_smartscreen", "scheduled_task"}.issubset(ids))


class TestSubscriptionParsing(unittest.TestCase):
    def test_clash_yaml_filters_high_risk_and_strips_secrets(self) -> None:
        parsed = subscription.parse_subscription_content(SAMPLE_CLASH_YAML, source_label="sample.yaml")
        self.assertEqual(len(parsed), 11)

        fake_lat = {
            "kr-home.example.com": (True, 42.0),
            "jp2.example.com": (True, 35.0),
            "us3.example.com": (True, 160.0),
            "sg4.example.com": (True, 60.0),
            "de1.example.com": (True, 220.0),
        }
        ranked = subscription.evaluate_and_rank_nodes(
            parsed,
            do_probe=True,
            probe_fn=lambda host, _p, _t: fake_lat.get(host, (False, None)),
        )
        self.assertEqual(ranked["safe_count"], 5)
        self.assertEqual(ranked["filtered_count"], 6)
        self.assertEqual(ranked["recommended"]["region"], "KR")
        self.assertIn("家宽", ranked["recommended"]["name"])

        serialized = json.dumps(ranked, ensure_ascii=False)
        for secret in ("super-secret-password", "secret-jp-password", "123e4567-e89b-12d3-a456-426614174000", "999e4567-e89b-12d3-a456-426614174999"):
            self.assertNotIn(secret, serialized)
        self.assertNotIn("_probe_host", serialized)

    def test_base64_uri_subscription_parsing(self) -> None:
        vmess_obj = {"ps": "🇯🇵 JP-Node-A", "add": "jp.example.com", "port": "443", "id": "11111111-2222-3333-4444-555555555555"}
        vmess_b64 = base64.b64encode(json.dumps(vmess_obj).encode("utf-8")).decode("ascii")
        raw_uris = "\n".join(
            [
                f"vmess://{vmess_b64}",
                "vless://aaaaaaaa-bbbb-cccc-dddd-eeeeeeeeeeee@kr.example.com:443#KR-Clean",
                "trojan://supersecretpw@hk.example.com:443#HK-Bad",
            ]
        )
        bundle = base64.b64encode(raw_uris.encode("utf-8")).decode("ascii")
        parsed = subscription.parse_subscription_content(bundle, source_label="b64")
        self.assertEqual(len(parsed), 3)
        ranked = subscription.evaluate_and_rank_nodes(parsed)
        self.assertEqual(ranked["safe_count"], 2)
        self.assertEqual(ranked["filtered_count"], 1)
        serialized = json.dumps(ranked)
        self.assertNotIn("supersecretpw", serialized)
        self.assertNotIn("aaaaaaaa-bbbb", serialized)

    def test_scan_local_subscriptions_isolated_dir(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sub_file = Path(tmp) / "clash.yaml"
            sub_file.write_text(SAMPLE_CLASH_YAML, encoding="utf-8")
            scanned = subscription.scan_local_subscriptions(search_roots=[Path(tmp)])
            self.assertEqual(len(scanned["scanned_files"]), 1)
            self.assertEqual(len(scanned["raw_nodes"]), 11)

    def test_region_regex_avoids_false_positives(self) -> None:
        self.assertEqual(subscription.classify_region("Status-CDN-Local-Node"), "UNKNOWN")
        self.assertEqual(subscription.classify_region("KR-Seoul-01"), "KR")
        self.assertEqual(subscription.classify_region("US-Plus-LA"), "US")


class TestRulesBackupAndDoctor(unittest.TestCase):
    def test_rules_bundle_and_doctor_pass(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            state_dir = Path(tmp) / "state"
            bundle = rules.generate_bundle(
                output_dir=state_dir,
                state_dir=state_dir,
                selected_node="KR-Home-01",
                safe_node_names=["KR-Home-01", "JP-Tokyo-02"],
                clients=["claude", "cursor", "chrome", "firefox"],
            )
            bm = backup.BackupManager(state_dir)
            apply_res = bm.apply_with_auto_rollback(bundle, reason="unit-test")
            self.assertTrue(apply_res["ok"])
            self.assertTrue(apply_res["backup_id"])

            # Verify no DIRECT in AI-Guard override and all anti-leak layers exist
            override_text = (state_dir / "clash-override.js").read_text(encoding="utf-8")
            self.assertIn("DST-PORT,443", override_text)
            self.assertIn("DST-PORT,3478", override_text)
            self.assertIn("PROCESS-NAME,Cursor", override_text)
            self.assertNotIn('"DIRECT"', override_text)

            # Verify Doctor with mocked IP-echo consistency
            def mock_fetch(url: str, _proxy: str, _timeout: float):
                if "country.is" in url:
                    return json.dumps({"country": "KR"}), ""
                return "ip=1.2.3.4\nloc=KR\n", ""

            rep = doctor.run_doctor(
                config_path=state_dir / "config.json",
                state_dir=state_dir,
                rules_dir=state_dir,
                dry_run=True,
                ip_fetch_fn=mock_fetch,
                claude_app_paths=[],
            )
            self.assertEqual(rep["overall"], "PASS")
            by_name = {c["name"]: c["status"] for c in rep["checks"]}
            self.assertEqual(by_name["exit_ip_consistency"], "PASS")
            self.assertEqual(by_name["clash_antileak_rules"], "PASS")
            self.assertEqual(by_name["firefox_browser_lock"], "PASS")
            self.assertEqual(by_name["chromium_browser_lock"], "PASS")
            self.assertEqual(by_name["claude_desktop_privacy"], "PASS")
            self.assertEqual(by_name["watchdog_state_machine"], "PASS")
            self.assertEqual(by_name["backup_readiness"], "PASS")

    def test_auto_rollback_on_verify_failure(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            state_dir = Path(tmp) / "state"
            existing = state_dir / "config.json"
            existing.parent.mkdir(parents=True, exist_ok=True)
            existing.write_text('{"original": true}\n', encoding="utf-8")
            new_file = state_dir / "new-rule.js"

            bm = backup.BackupManager(state_dir)
            res = bm.apply_with_auto_rollback(
                {existing: '{"broken": true}\n', new_file: "bad rule"},
                reason="fail-test",
                verify_fn=lambda: False,
            )
            self.assertFalse(res["ok"])
            self.assertTrue(res["rolled_back"])
            self.assertEqual(existing.read_text(encoding="utf-8"), '{"original": true}\n')
            self.assertFalse(new_file.exists())

    def test_explicit_rollback_restores_previous(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            state_dir = Path(tmp) / "state"
            cfg = state_dir / "config.json"
            cfg.parent.mkdir(parents=True, exist_ok=True)
            cfg.write_text('{"v": 1}\n', encoding="utf-8")
            extra = state_dir / "extra.js"

            bm = backup.BackupManager(state_dir)
            apply_res = bm.apply_with_auto_rollback({cfg: '{"v": 2}\n', extra: "hello"}, reason="upgrade")
            self.assertTrue(apply_res["ok"])
            self.assertEqual(cfg.read_text(encoding="utf-8"), '{"v": 2}\n')
            self.assertTrue(extra.exists())

            rb = bm.rollback("latest")
            self.assertTrue(rb["ok"])
            self.assertEqual(cfg.read_text(encoding="utf-8"), '{"v": 1}\n')
            self.assertFalse(extra.exists())


class TestCLIEndToEnd(unittest.TestCase):
    def _run_cli(self, args: list[str]) -> tuple[int, str]:
        buf = io.StringIO()
        with redirect_stdout(buf):
            code = cli.main(args)
        return code, buf.getvalue()

    def test_configure_dry_run_and_apply_and_rollback(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            sub_path = Path(tmp) / "sub.yaml"
            sub_path.write_text(SAMPLE_CLASH_YAML, encoding="utf-8")
            state_dir = Path(tmp) / "state"

            # Dry run
            code, out = self._run_cli(
                [
                    "configure",
                    "--state-dir",
                    str(state_dir),
                    "--file",
                    str(sub_path),
                    "--no-system-scan",
                    "--no-host-probe",
                    "--auto-select",
                    "--dry-run",
                    "--json",
                ]
            )
            self.assertEqual(code, 0)
            data = json.loads(out)
            self.assertTrue(data["dry_run"])
            self.assertFalse((state_dir / "config.json").exists())
            self.assertIn("KR", data["selected_node"])

            # Apply in isolated temp dir
            code, out = self._run_cli(
                [
                    "configure",
                    "--state-dir",
                    str(state_dir),
                    "--file",
                    str(sub_path),
                    "--no-system-scan",
                    "--no-host-probe",
                    "--node",
                    "🇯🇵 日本 JP-Tokyo-02",
                    "--json",
                ]
            )
            self.assertEqual(code, 0)
            data = json.loads(out)
            self.assertEqual(data["selected_node"], "🇯🇵 日本 JP-Tokyo-02")
            self.assertTrue((state_dir / "config.json").exists())
            self.assertTrue((state_dir / "clash-override.js").exists())

            # Rollback removes newly generated files cleanly
            code, out = self._run_cli(["rollback", "--state-dir", str(state_dir), "--json"])
            self.assertEqual(code, 0)
            rb = json.loads(out)
            self.assertTrue(rb["ok"])
            self.assertFalse((state_dir / "config.json").exists())

    def test_export_prompts_and_skill_validator(self) -> None:
        for client in sorted(prompts.PROMPTS):
            code, out = self._run_cli(["export-prompt", client])
            self.assertEqual(code, 0)
            self.assertTrue(len(out) > 50)
        self.assertIn("豆包", prompts.get_prompt("doubao"))
        self.assertIn("DeepSeek", prompts.get_prompt("deepseek"))

        proc = subprocess.run(
            [sys.executable, str(ROOT / "skills" / "ai-ip-guard" / "scripts" / "validate_skill.py")],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(proc.returncode, 0, msg=proc.stdout + proc.stderr)


class TestPrivacyAuditAndCleanup(unittest.TestCase):
    def test_audit_claude_desktop_states(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            # Not installed
            res_none = cleanup.audit_claude_desktop(search_paths=[root / "missing.app"])
            self.assertEqual(res_none["status"], "PASS")
            self.assertFalse(res_none["installed"])

            # Safe baseline version without legacy binary
            clean_app = root / "Clean.app"
            clean_app.mkdir()
            (clean_app / "VERSION").write_text("20.3155.2\n", encoding="utf-8")
            res_clean = cleanup.audit_claude_desktop(search_paths=[clean_app])
            self.assertEqual(res_clean["status"], "PASS")
            self.assertEqual(res_clean["version"], "20.3155.2")

            # Outdated version without legacy binary -> WARN
            old_app = root / "Old.app"
            old_app.mkdir()
            (old_app / "VERSION").write_text("1.9.0\n", encoding="utf-8")
            res_old = cleanup.audit_claude_desktop(search_paths=[old_app])
            self.assertEqual(res_old["status"], "WARN")

            # Legacy umber-finch.bin present -> FAIL
            bad_app = root / "Bad.app"
            (bad_app / "Contents" / "Resources").mkdir(parents=True)
            (bad_app / "VERSION").write_text("20.3100.0\n", encoding="utf-8")
            (bad_app / "Contents" / "Resources" / "umber-finch.bin").write_bytes(b"fake")
            res_bad = cleanup.audit_claude_desktop(search_paths=[bad_app])
            self.assertEqual(res_bad["status"], "FAIL")
            self.assertTrue(len(res_bad["legacy_artifacts"]) == 1)

    def test_cleanup_dry_run_and_apply_preserves_settings(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp) / "home"
            state_dir = Path(tmp) / "state"
            app_support = home / "Library" / "Application Support" / "Claude"
            app_support.mkdir(parents=True)
            (app_support / "cookies.db").write_text("old-cookie", encoding="utf-8")

            profile = home / ".config" / "ai-ip-guard" / "browser-profiles" / "AI-Dedicated"
            profile.mkdir(parents=True)
            (profile / "Local State").write_text("{}", encoding="utf-8")

            cli_cache = home / ".claude" / "cache"
            cli_cache.mkdir(parents=True)
            (cli_cache / "item").write_text("cached", encoding="utf-8")

            settings = home / ".claude" / "settings.json"
            settings.write_text('{"keep": true}\n', encoding="utf-8")
            cli_session = home / ".claude.json"
            cli_session.write_text('{"old_session": true}\n', encoding="utf-8")

            # Dry run must not remove anything
            targets = cleanup.discover_cleanup_targets(os_name="darwin", home_dir=home, include_cli_session=False)
            self.assertEqual(len(targets), 3)
            dry = cleanup.run_cleanup(targets, state_dir=state_dir, dry_run=True)
            self.assertTrue(dry["ok"])
            self.assertTrue(app_support.exists())
            self.assertTrue(cli_session.exists())

            # Apply quarantines targets into backup_dir while keeping settings.json and .claude.json untouched
            applied = cleanup.run_cleanup(targets, state_dir=state_dir, dry_run=False, backup_first=True)
            self.assertTrue(applied["ok"])
            self.assertFalse(app_support.exists())
            self.assertFalse(profile.exists())
            self.assertFalse(cli_cache.exists())
            self.assertTrue(Path(applied["backup_dir"]).exists())
            self.assertTrue(settings.exists())
            self.assertTrue(cli_session.exists())

    def test_cli_privacy_check_and_cleanup(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            app = root / "Claude.app"
            app.mkdir()
            (app / "VERSION").write_text("20.3155.2\n", encoding="utf-8")

            buf = io.StringIO()
            with redirect_stdout(buf):
                code = cli.main(["privacy-check", "--app-path", str(app), "--json"])
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(buf.getvalue())["status"], "PASS")

            buf2 = io.StringIO()
            with redirect_stdout(buf2):
                code2 = cli.main(["cleanup", "--home-dir", str(root), "--state-dir", str(root / "state"), "--json"])
            self.assertEqual(code2, 0)
            self.assertTrue(json.loads(buf2.getvalue())["dry_run"])


if __name__ == "__main__":
    unittest.main()
