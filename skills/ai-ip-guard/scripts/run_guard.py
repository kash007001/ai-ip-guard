#!/usr/bin/env python3
"""
Standalone launcher bundled inside skills/ai-ip-guard/scripts/.
Finds the ai-ip-guard repo/engine automatically, or guides Mainland-friendly clone.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
REPO_CANDIDATES = [
    SKILL_DIR.parent.parent,  # inside cloned repo: <repo>/skills/ai-ip-guard
    Path.cwd(),
    Path.home() / "ai-ip-guard",
    Path.home() / ".local" / "share" / "ai-ip-guard",
]


def find_ctl() -> Path | None:
    env_root = os.environ.get("AI_IP_GUARD_HOME", "").strip()
    if env_root:
        cand = Path(env_root).expanduser() / "scripts" / "ai-ip-guard-ctl.py"
        if cand.exists():
            return cand
    for root in REPO_CANDIDATES:
        cand = root / "scripts" / "ai-ip-guard-ctl.py"
        if cand.exists():
            return cand
    return None


def main() -> int:
    ctl = find_ctl()
    if ctl is None:
        print(
            "[INFO] 未在本机找到 ai-ip-guard 引擎仓库。请先任选其一克隆（国内用户首选加速镜像）：\n"
            "  git clone https://ghfast.top/https://github.com/kash007001/ai-ip-guard.git ~/.local/share/ai-ip-guard\n"
            "  或官方直连:\n"
            "  git clone https://github.com/kash007001/ai-ip-guard.git ~/.local/share/ai-ip-guard\n"
            "或设置环境变量 AI_IP_GUARD_HOME 指向你的仓库路径。",
            file=sys.stderr,
        )
        return 2
    return subprocess.call([sys.executable, str(ctl), *sys.argv[1:]])


if __name__ == "__main__":
    raise SystemExit(main())
