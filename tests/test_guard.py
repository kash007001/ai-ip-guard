#!/usr/bin/env python3
"""
Cross-platform unit & mock integration tests for AI IP Guard.
Tests all health-check adapters and the freeze/unfreeze/kill state machine
without touching the host network or real user processes.
"""

from __future__ import annotations

import http.server
import json
import os
import socket
import socketserver
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from typing import Any, Dict, List, Sequence

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import ai_ip_guard as guard  # noqa: E402


class FakeController(guard.ProcessController):
    """Records freeze/unfreeze/kill calls without touching real OS processes."""

    def __init__(self, pids: List[int]) -> None:
        super().__init__({}, dry_run=False)
        self._pids = list(pids)
        self.events: List[tuple] = []

    def list_matching_pids(self) -> List[int]:
        return list(self._pids)

    def freeze(self, pids: Sequence[int]) -> List[int]:
        self.events.append(("freeze", list(pids)))
        return list(pids)

    def unfreeze(self, pids: Sequence[int]) -> List[int]:
        self.events.append(("unfreeze", list(pids)))
        return list(pids)

    def kill(self, pids: Sequence[int]) -> List[int]:
        self.events.append(("kill", list(pids)))
        return list(pids)


class MockClashState:
    def __init__(self) -> None:
        self.mode = "rule"
        self.tun_enable = True
        self.now = "US-Clean-01"
        self.delay = 0.0
        self.raw_override: Any = None
        self.status_code = 200
        self.deleted_connections = 0


def start_mock_http_clash(state: MockClashState):
    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, format: str, *args: Any) -> None:
            return

        def do_GET(self) -> None:
            if state.delay > 0:
                time.sleep(state.delay)
            if state.status_code != 200:
                self.send_response(state.status_code)
                self.end_headers()
                return
            if state.raw_override is not None:
                body = state.raw_override.encode("utf-8")
            elif self.path == "/configs":
                body = json.dumps({"mode": state.mode, "tun": {"enable": state.tun_enable}}).encode("utf-8")
            elif self.path.startswith("/proxies/"):
                body = json.dumps({"now": state.now}).encode("utf-8")
            elif self.path == "/country":
                body = json.dumps({"country": state.now}).encode("utf-8")
            else:
                self.send_response(404)
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            try:
                self.wfile.write(body)
            except BrokenPipeError:
                pass

        def do_DELETE(self) -> None:
            if self.path == "/connections":
                state.deleted_connections += 1
                self.send_response(204)
                self.end_headers()
                return
            self.send_response(404)
            self.end_headers()

    class ReusableTCPServer(socketserver.ThreadingTCPServer):
        allow_reuse_address = True

    server = ReusableTCPServer(("127.0.0.1", 0), Handler)
    port = server.server_address[1]
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server, port


class TestEngineStateMachine(unittest.TestCase):
    def setUp(self) -> None:
        self.tmpdir = tempfile.TemporaryDirectory()
        self.log_path = Path(self.tmpdir.name) / "test.log"
        self.logger = guard.GuardLogger(self.log_path, verbose=False)

    def tearDown(self) -> None:
        self.tmpdir.cleanup()

    def _make_engine(self, status_seq: List[guard.CheckResult], pids: List[int] = None):
        seq = iter(status_seq)
        ctrl = FakeController(pids if pids is not None else [1001, 1002])
        cfg = {
            "max_consecutive_timeouts": 3,
            "freeze_on_timeout": True,
            "checks": {"proxy_port": {"enabled": True}},
        }
        engine = guard.IPGuardEngine(
            config=cfg,
            controller=ctrl,
            logger=self.logger,
            check_runners={"proxy_port": lambda _: next(seq)},
        )
        return engine, ctrl

    def test_normal_ok(self) -> None:
        engine, ctrl = self._make_engine([guard.CheckResult("proxy_port", "ok", "open")])
        self.assertEqual(engine.step(), "ok")
        self.assertEqual(ctrl.events, [])

    def test_idle_when_no_target_running(self) -> None:
        engine, ctrl = self._make_engine([], pids=[])
        self.assertEqual(engine.step(), "idle")
        self.assertEqual(ctrl.events, [])

    def test_timeout_freeze_then_recover_unfreeze(self) -> None:
        engine, ctrl = self._make_engine(
            [
                guard.CheckResult("proxy_port", "timeout", "t1", "timeout"),
                guard.CheckResult("proxy_port", "timeout", "t2", "timeout"),
                guard.CheckResult("proxy_port", "ok", "open", "0"),
            ]
        )
        self.assertEqual(engine.step(), "frozen")
        self.assertEqual(engine.step(), "frozen")
        self.assertEqual(engine.step(), "unfrozen")
        self.assertEqual(engine.state.consecutive_timeouts, 0)
        self.assertEqual(
            [e[0] for e in ctrl.events],
            ["freeze", "freeze", "unfreeze"],
        )

    def test_three_consecutive_timeouts_kill(self) -> None:
        engine, ctrl = self._make_engine(
            [
                guard.CheckResult("proxy_port", "timeout", "t1", "timeout"),
                guard.CheckResult("proxy_port", "timeout", "t2", "timeout"),
                guard.CheckResult("proxy_port", "timeout", "t3", "timeout"),
            ]
        )
        self.assertEqual(engine.step(), "frozen")
        self.assertEqual(engine.step(), "frozen")
        self.assertEqual(engine.step(), "killed")
        self.assertEqual([e[0] for e in ctrl.events], ["freeze", "freeze", "kill"])

    def test_definite_fail_instant_kill(self) -> None:
        engine, ctrl = self._make_engine(
            [guard.CheckResult("clash_api", "fail", "forbidden_node:DIRECT", "forbidden_node")]
        )
        self.assertEqual(engine.step(), "killed")
        self.assertEqual(ctrl.events, [("kill", [1001, 1002])])


class TestMockAdapters(unittest.TestCase):
    def setUp(self) -> None:
        self.state = MockClashState()
        self.server, self.port = start_mock_http_clash(self.state)
        self.base_url = f"http://127.0.0.1:{self.port}"

    def tearDown(self) -> None:
        self.server.shutdown()
        self.server.server_close()

    def test_clash_api_scenarios(self) -> None:
        cfg = {
            "api_url": self.base_url,
            "timeout_seconds": 0.4,
            "required_mode": "rule",
            "require_tun": True,
            "proxy_group": "AI-Guard",
            "forbidden_nodes": ["DIRECT", "REJECT"],
        }
        # Healthy
        self.assertEqual(guard.check_clash_api(cfg).status, "ok")

        # Mode mismatch -> immediate fail
        self.state.mode = "direct"
        res = guard.check_clash_api(cfg)
        self.assertEqual(res.status, "fail")
        self.assertIn("mode_mismatch", res.reason)
        self.state.mode = "rule"

        # TUN disabled -> immediate fail
        self.state.tun_enable = False
        res = guard.check_clash_api(cfg)
        self.assertEqual(res.status, "fail")
        self.assertEqual(res.reason, "tun_disabled")
        self.state.tun_enable = True

        # Node DIRECT -> immediate fail
        self.state.now = "DIRECT"
        res = guard.check_clash_api(cfg)
        self.assertEqual(res.status, "fail")
        self.assertIn("forbidden_node", res.reason)

        # Node REJECT -> immediate fail
        self.state.now = "REJECT"
        self.assertEqual(guard.check_clash_api(cfg).status, "fail")
        self.state.now = "US-Clean-01"

        # Invalid JSON -> immediate fail
        self.state.raw_override = "not-json"
        self.assertEqual(guard.check_clash_api(cfg).status, "fail")
        self.state.raw_override = None

        # Timeout -> timeout
        self.state.delay = 0.7
        self.assertEqual(guard.check_clash_api(cfg).status, "timeout")
        self.state.delay = 0.0

    def test_proxy_port_adapter(self) -> None:
        ok_res = guard.check_proxy_port({"host": "127.0.0.1", "port": self.port, "timeout_seconds": 0.5})
        self.assertEqual(ok_res.status, "ok")

        # Closed port -> fail (connection refused)
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            s.bind(("127.0.0.1", 0))
            unused_port = s.getsockname()[1]
        # Windows loopback TCP SYN retries take ~2s before returning WSAECONNREFUSED.
        closed_timeout = 3.5 if sys.platform == "win32" else 0.5
        fail_res = guard.check_proxy_port({"host": "127.0.0.1", "port": unused_port, "timeout_seconds": closed_timeout})
        self.assertEqual(fail_res.status, "fail")

    def test_exit_ip_adapter(self) -> None:
        self.state.now = "US"
        cfg = {
            "url": f"{self.base_url}/country",
            "proxy_url": "",
            "country_field": "country",
            "timeout_seconds": 1.0,
            "allowed_countries": ["US", "JP", "SG"],
            "forbidden_countries": ["CN", "HK"],
        }
        self.assertEqual(guard.check_exit_ip(cfg).status, "ok")

        self.state.now = "CN"
        res = guard.check_exit_ip(cfg)
        self.assertEqual(res.status, "fail")
        self.assertIn("forbidden_country", res.reason)

        self.state.now = "DE"
        res = guard.check_exit_ip(cfg)
        self.assertEqual(res.status, "fail")
        self.assertIn("country_not_allowed", res.reason)

    @unittest.skipIf(sys.platform == "win32", "Unix domain sockets not used for Clash on Windows")
    def test_clash_unix_socket_missing(self) -> None:
        res = guard.check_clash_api({"unix_socket": "/tmp/nonexistent-ai-ip-guard.sock", "timeout_seconds": 0.3})
        self.assertEqual(res.status, "fail")
        self.assertEqual(res.reason, "configs_socket_missing")

    def test_close_clash_connections_on_kill(self) -> None:
        ok = guard.close_clash_connections(
            {"enabled": True, "api_url": self.base_url, "close_connections_on_kill": True}
        )
        self.assertTrue(ok)
        self.assertEqual(self.state.deleted_connections, 1)


if __name__ == "__main__":
    unittest.main()
