#!/usr/bin/env python3
"""
Validator for the skills/ai-ip-guard Agent Skill package.
Checks YAML frontmatter, required fields, referenced files, and zero leaked secret patterns.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

SKILL_DIR = Path(__file__).resolve().parent.parent
SKILL_MD = SKILL_DIR / "SKILL.md"
REPO_ROOT = SKILL_DIR.parent.parent

REQUIRED_REFS = [
    "references/install-clients.md",
    "references/deepseek-system-prompt.md",
    "references/doubao-work-mode.md",
    "references/permissions-macos-windows.md",
    "scripts/run_guard.py",
]

SECRET_LEAK_PATTERNS = [
    re.compile(r"sk-ant-[A-Za-z0-9\-_]{10,}"),
    re.compile(r"api[_-]?key\s*=\s*['\"][A-Za-z0-9]{16,}['\"]", re.IGNORECASE),
    re.compile(r"vmess://[A-Za-z0-9+/=]{24,}", re.IGNORECASE),
]


def parse_frontmatter(text: str) -> dict[str, str]:
    if not text.startswith("---\n"):
        raise ValueError("SKILL.md must start with YAML frontmatter '---'")
    end = text.find("\n---", 4)
    if end == -1:
        raise ValueError("SKILL.md YAML frontmatter closing '---' not found")
    block = text[4:end]
    result: dict[str, str] = {}
    current_key = ""
    buf: list[str] = []
    for line in block.splitlines():
        if re.match(r"^[A-Za-z0-9_-]+\s*:", line):
            if current_key:
                result[current_key] = " ".join(buf).strip()
            k, v = line.split(":", 1)
            current_key = k.strip()
            val = v.strip()
            buf = [] if val in (">", ">-", "|", "|-") else [val]
        elif current_key:
            buf.append(line.strip())
    if current_key:
        result[current_key] = " ".join(buf).strip()
    return result


def main() -> int:
    errors: list[str] = []
    if not SKILL_MD.exists():
        print(f"[FAIL] Missing {SKILL_MD}", file=sys.stderr)
        return 1

    text = SKILL_MD.read_text(encoding="utf-8")
    try:
        fm = parse_frontmatter(text)
    except Exception as exc:
        print(f"[FAIL] Frontmatter error: {exc}", file=sys.stderr)
        return 1

    if fm.get("name") != "ai-ip-guard":
        errors.append(f"Expected frontmatter name='ai-ip-guard', got {fm.get('name')!r}")
    if len(fm.get("description", "")) < 40:
        errors.append("Frontmatter description is too short (< 40 chars)")

    for rel in REQUIRED_REFS:
        target = SKILL_DIR / rel
        if not target.exists():
            errors.append(f"Missing required skill file: {rel}")

    # Verify all relative markdown links inside SKILL.md resolve.
    for match in re.finditer(r"\]\((\./[^)#]+)\)", text):
        rel_link = match.group(1)
        if not (SKILL_DIR / rel_link).exists():
            errors.append(f"Broken relative link in SKILL.md: {rel_link}")

    # Scan skill files for accidental secret leakage.
    for fpath in SKILL_DIR.rglob("*"):
        if not fpath.is_file() or fpath.suffix not in (".md", ".py", ".txt", ".json", ".yaml"):
            continue
        content = fpath.read_text(encoding="utf-8", errors="ignore")
        for pat in SECRET_LEAK_PATTERNS:
            if pat.search(content):
                errors.append(f"Potential secret pattern found in {fpath.relative_to(REPO_ROOT)}")

    if errors:
        for e in errors:
            print(f"[FAIL] {e}", file=sys.stderr)
        return 1

    print("[PASS] skills/ai-ip-guard passed structure, frontmatter, link, and secret-hygiene validation.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
