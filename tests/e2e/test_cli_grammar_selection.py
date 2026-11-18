"""CLI 按扩展名选语言包（config/tpc_config.json `languages` 表）。

判据：`tpc check <c 文件> --tree` 必须用 C 语言包（图里出现 include 边），
而不是默认 Verilog 包（空图）；混合语言入口 fail-fast。
"""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]
_REF = _ROOT / "tests" / "e2e" / "samples" / "real" / "ref"


def _run(args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "main.py", *args],
        cwd=_ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


def test_check_c_uses_c_grammar_tree(tmp_path: Path) -> None:
    (tmp_path / "a.h").write_text("int f(void);\n", encoding="utf-8")
    (tmp_path / "main.c").write_text(
        '#include "a.h"\nint main(void){return 0;}\n', encoding="utf-8"
    )
    r = _run(
        ["check", str(tmp_path / "main.c"), "--include", str(tmp_path), "--tree"]
    )
    assert r.returncode == 0, r.stderr
    assert "● main.c" in r.stdout
    assert "[include] a.h" in r.stdout, r.stdout


def test_mixed_language_entries_fail_fast(tmp_path: Path) -> None:
    (tmp_path / "main.c").write_text("int main(void){return 0;}\n", encoding="utf-8")
    r = _run(["check", str(_REF / "ref_uart.v"), str(tmp_path / "main.c")])
    assert r.returncode != 0
    assert "混合语言入口不受支持" in r.stderr
