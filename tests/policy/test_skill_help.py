"""技能文档 ↔ CLI `--help` 一致性门禁（TODO §3.4）。

判据：仓库内的技能与 `--help` 一致（绿）；伪造一个不存在的子命令/开关 → 红。
"""

from __future__ import annotations

from pathlib import Path

from policy.check_skill_help import collect_problems


def test_repo_skill_matches_help() -> None:
    assert collect_problems() == []


def test_flags_unknown_subcommand(tmp_path: Path) -> None:
    p = tmp_path / "SKILL.md"
    p.write_text("用 `tpc nope FILE` 试试。\n", encoding="utf-8")
    problems = collect_problems(p)
    assert problems and "nope" in problems[0]


def test_flags_unknown_flag(tmp_path: Path) -> None:
    p = tmp_path / "SKILL.md"
    p.write_text("用 `tpc lint --not-a-flag FILE`。\n", encoding="utf-8")
    problems = collect_problems(p)
    assert problems and "--not-a-flag" in problems[0]
