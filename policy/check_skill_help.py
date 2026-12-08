#!/usr/bin/env python3
"""check_skill_help.py — 技能文档与 CLI `--help` 的一致性门禁（TODO §3.4）。

判据：`skills/tpc/SKILL.md` 里列出的每个 `tpc <子命令> …` 与每个 `--开关`，
必须真的存在于 `python main.py <子命令> --help`（子命令本身在顶层 --help 里）。
技能滞后于 CLI（或 CLI 改名）→ 红；只做字符串比对，不执行语言包逻辑。

Doc: skills/tpc/SKILL.md（单一来源）/ tests/policy/test_skill_help.py
"""

from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL = ROOT / "skills" / "tpc" / "SKILL.md"

# `tpc format FILE` / `tpc check FILE [FILE…]` / `tpc config dump`
_CMD_RE = re.compile(r"`(tpc[^`]+)`")
_PLACEHOLDER = re.compile(r"^[A-Z][A-Z…\[\]{}|]*$")


def _help(*args: str) -> str:
    proc = subprocess.run(
        [sys.executable, "main.py", *args, "--help"],
        cwd=ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return proc.stdout + proc.stderr


def _commands(text: str) -> list[tuple[str, list[str]]]:
    """(子命令, [开关…]) 列表——按文档出现序，去重。"""
    seen: dict[str, set[str]] = {}
    for raw in _CMD_RE.findall(text):
        tokens = raw.split()[1:]  # 去掉 "tpc"
        if not tokens:
            continue
        sub = tokens[0]
        if sub.startswith("-") or _PLACEHOLDER.match(sub):
            continue
        flags = {t.split("=", 1)[0] for t in tokens if t.startswith("--")}
        seen.setdefault(sub, set()).update(flags)
    return [(sub, sorted(flags)) for sub, flags in seen.items()]


def collect_problems(skill_path: Path = SKILL) -> list[str]:
    if not skill_path.exists():
        return [f"技能文件不存在: {skill_path}"]
    text = skill_path.read_text(encoding="utf-8")
    top = _help()
    problems: list[str] = []
    for sub, flags in _commands(text):
        if sub not in top:
            problems.append(f"tpc {sub}：顶层 --help 里没有这个子命令")
            continue
        sub_help = _help(sub)
        if "usage:" not in sub_help:
            problems.append(f"tpc {sub}：--help 没有 usage 行（子命令不可用？）")
            continue
        for flag in flags:
            if flag not in sub_help:
                problems.append(f"tpc {sub} {flag}：子命令 --help 里没有这个开关")
    return problems


def main() -> int:
    problems = collect_problems()
    if problems:
        print("[skill] SKILL.md 与 CLI --help 不一致：")
        for p in problems:
            print("  - " + p)
        return 1
    print("[skill] skills/tpc/SKILL.md 与 --help 一致")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())