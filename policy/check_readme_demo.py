#!/usr/bin/env python3
"""check_readme_demo.py — README 的 demo 块必须等于工具的真实输出（生成式门禁）。

判据：README.md 里带 "// ---- tpc <命令> ----" 标记行的那段代码块——
  · 标记行之前必须与 fixture docs/demo/<file> 逐字一致；
  · 标记行之后必须与 python main.py <命令>（cwd = fixture 目录）的
    真实 stdout 逐字一致（行尾归一后比较）。
任一不符 → 红。--write 用 fixture + 真实输出重写该块，这是唯一的生成路径。

动机：demo 的手抄 before/after 会静默漂移（2026-12 实测 README 的输出块还留着
")" 前置空格与旧列宽，两处都是引擎改过之后的形态）。块内自带命令行，所以
"demo 可读"与"demo 可重跑"是同一件事——不会出现文档说 A、工具做 B。

Doc: README.md / docs/demo/type_ext.v
"""

from __future__ import annotations

import argparse
import re
import shlex
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
README = ROOT / "README.md"
DEMO_DIR = ROOT / "docs" / "demo"

# // ---- tpc expand type_ext.v ----
_MARKER = re.compile(r"^//\s*-{3,}\s*(tpc\s+.+?)\s*-{3,}\s*$")
_FENCE = "```"


def _fences(lines: list[str]) -> list[tuple[int, int]]:
    """(开围栏行, 闭围栏行) 的行号对——围栏内不再嵌套。"""
    spans: list[tuple[int, int]] = []
    i = 0
    while i < len(lines):
        if lines[i].startswith(_FENCE):
            j = i + 1
            while j < len(lines) and not lines[j].startswith(_FENCE):
                j += 1
            if j < len(lines):
                spans.append((i, j))
            i = j + 1
        else:
            i += 1
    return spans


def _demo_blocks(lines: list[str]) -> list[tuple[int, int, str]]:
    """(开围栏行, 标记行, 命令) 列表——只认带标记的块。"""
    out: list[tuple[int, int, str]] = []
    for start, end in _fences(lines):
        for i in range(start + 1, end):
            m = _MARKER.match(lines[i])
            if m:
                out.append((start, i, m.group(1)))
                break
    return out


def _normalize(text: str) -> str:
    """行尾归一：Windows 的文本模式会把 LF 翻成 CRLF。"""
    return text.replace("\r\n", "\n").replace("\r", "\n").rstrip("\n")


def _first_diff(expected: str, actual: str, label: str) -> str | None:
    e = expected.split("\n")
    a = actual.split("\n")
    for i in range(max(len(e), len(a))):
        ev = e[i] if i < len(e) else "<缺行>"
        av = a[i] if i < len(a) else "<缺行>"
        if ev != av:
            return f"{label}第 {i + 1} 行不一致：文档里是 {av!r}，应为 {ev!r}"
    return None


def _run(command: str, demo_dir: Path) -> tuple[str, str | None]:
    """跑标记里的命令，返回 (stdout 归一, 错误说明或 None)。"""
    tokens = shlex.split(command)
    if not tokens or tokens[0] != "tpc":
        return "", f"标记命令必须以 tpc 开头：{command!r}"
    args = tokens[1:]
    if len(args) < 2:
        return "", f"标记命令要 tpc <子命令> <fixture> 形态：{command!r}"
    if Path(args[-1]).name != args[-1]:
        return "", f"标记命令的 fixture 必须是纯文件名（放在 docs/demo/）：{command!r}"
    fixture = demo_dir / args[-1]
    if not fixture.is_file():
        return "", f"fixture 不存在：{fixture}"
    proc = subprocess.run(
        [sys.executable, str(ROOT / "main.py"), *args],
        cwd=demo_dir,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode != 0:
        tail = (proc.stderr or proc.stdout).strip().splitlines()[-1:] or ["<无输出>"]
        return "", f"{command} 退出码 {proc.returncode}：{tail[0]}"
    return _normalize(proc.stdout), None


def collect_problems(readme: Path = README, root: Path = ROOT) -> list[str]:
    """检查 README 的每个 demo 块；返回问题清单（空 = 绿）。"""
    demo_dir = root / "docs" / "demo"
    if not readme.is_file():
        return [f"README 不存在：{readme}"]
    lines = _normalize(readme.read_text(encoding="utf-8")).split("\n")
    blocks = _demo_blocks(lines)
    if not blocks:
        return ["README 里没有 // ---- tpc <命令> ---- 标记的 demo 块"]
    problems: list[str] = []
    for start, marker, command in blocks:
        end = next(e for s, e in _fences(lines) if s == start)
        body_in = "\n".join(lines[start + 1 : marker])
        body_out = "\n".join(lines[marker + 1 : end])
        fixture = demo_dir / shlex.split(command)[-1]
        if fixture.is_file():
            want_in = _normalize(fixture.read_text(encoding="utf-8"))
            diff = _first_diff(want_in, _normalize(body_in), "输入段")
            if diff:
                problems.append(f"README:{start + 1} demo 块输入段 != {fixture.name}：{diff}")
        actual, err = _run(command, demo_dir)
        if err:
            problems.append(f"README:{start + 1} demo 块无法重跑：{err}")
            continue
        diff = _first_diff(actual, _normalize(body_out), "输出段")
        if diff:
            problems.append(f"README:{start + 1} demo 块输出段 != 实测（跑 {command}）：{diff}")
    return problems


def regenerate(readme: Path = README, root: Path = ROOT) -> int:
    """用 fixture + 实测输出重写每个 demo 块，返回重写的块数。"""
    demo_dir = root / "docs" / "demo"
    lines = _normalize(readme.read_text(encoding="utf-8")).split("\n")
    blocks = _demo_blocks(lines)
    out: list[str] = []
    cursor = 0
    for start, marker, command in blocks:
        end = next(e for s, e in _fences(lines) if s == start)
        fixture = demo_dir / shlex.split(command)[-1]
        actual, err = _run(command, demo_dir)
        if err:
            raise SystemExit(f"[readme] 无法重生成 demo 块：{err}")
        out.extend(lines[cursor : start + 1])
        out.extend(_normalize(fixture.read_text(encoding="utf-8")).split("\n"))
        out.append(lines[marker])
        out.extend(actual.split("\n") if actual else [])
        cursor = end
    out.extend(lines[cursor:])
    if blocks:
        readme.write_text("\n".join(out).rstrip("\n") + "\n", encoding="utf-8", newline="\n")
    return len(blocks)


def main() -> int:
    ap = argparse.ArgumentParser(description="README demo 块 <-> 工具真实输出")
    ap.add_argument("--write", action="store_true", help="用 fixture + 实测输出重写 demo 块")
    args = ap.parse_args()
    if args.write:
        n = regenerate()
        print(f"[readme] 重写 {n} 个 demo 块")
        return 0
    problems = collect_problems()
    if problems:
        print("[readme] README 的 demo 块与工具输出不一致：")
        for p in problems:
            print("  - " + p)
        print("  修法：python policy/check_readme_demo.py --write")
        return 1
    print("[readme] README demo 块 = 工具真实输出")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
