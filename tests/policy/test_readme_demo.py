"""README demo 块 ↔ 工具真实输出（生成式门禁）。

判据：仓库 README 的 demo 块与 `tpc expand` 实测一致（绿）；
把输出段/输入段改一个字（模拟手抄漂移）→ 红；标记行缺失 → 红；
`--write`（regenerate）能把漂移还原成工具输出。
"""

from __future__ import annotations

from pathlib import Path
from typing import Callable

import policy.check_readme_demo as gate

ROOT = Path(__file__).resolve().parent.parent.parent


def _copy_with(tmp_path: Path, mutate: Callable[[list[str], int, int], None]) -> Path:
    """复制仓库 README，并按 (开围栏行, 标记行) 改动，写到 tmp。"""
    lines = gate.README.read_text(encoding="utf-8").split("\n")
    start, marker, _command = gate._demo_blocks(lines)[0]
    mutate(lines, start, marker)
    out = tmp_path / "README.md"
    out.write_text("\n".join(lines), encoding="utf-8", newline="\n")
    return out


def test_repo_readme_matches_tool() -> None:
    assert gate.collect_problems() == []


def test_stale_output_is_red(tmp_path: Path) -> None:
    def mutate(lines: list[str], _start: int, marker: int) -> None:
        lines[marker + 2] = lines[marker + 2] + "  # 手抄漂移"

    problems = gate.collect_problems(_copy_with(tmp_path, mutate))
    assert len(problems) == 1 and "输出段" in problems[0]


def test_input_drift_is_red(tmp_path: Path) -> None:
    def mutate(lines: list[str], start: int, _marker: int) -> None:
        lines[start + 1] = "type spi {  // 与 fixture 不一致"

    problems = gate.collect_problems(_copy_with(tmp_path, mutate))
    assert len(problems) == 1 and "输入段" in problems[0]


def test_missing_marker_is_red(tmp_path: Path) -> None:
    def mutate(lines: list[str], _start: int, marker: int) -> None:
        lines[marker] = "// 标记被删掉"

    problems = gate.collect_problems(_copy_with(tmp_path, mutate))
    assert problems and "没有" in problems[0]


def test_missing_fixture_is_red(tmp_path: Path) -> None:
    def mutate(lines: list[str], _start: int, marker: int) -> None:
        lines[marker] = "// ---- tpc expand no_such_file.v ----"

    problems = gate.collect_problems(_copy_with(tmp_path, mutate))
    assert problems and "no_such_file.v" in problems[0]


def test_write_restores_tool_output(tmp_path: Path) -> None:
    def mutate(lines: list[str], _start: int, marker: int) -> None:
        lines[marker + 2] = "module top(  // 漂移"

    stale = _copy_with(tmp_path, mutate)
    assert gate.collect_problems(stale) != []
    assert gate.regenerate(stale) == 1
    assert gate.collect_problems(stale) == []
    assert stale.read_text(encoding="utf-8") == gate.README.read_text(encoding="utf-8")
