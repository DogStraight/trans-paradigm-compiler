"""CLI 入口一致性：管线指令按扩展名选包 + check/lint 目录批处理。

判据（改前红）：
  1. `tpc expand <c 文件>` 曾固定用默认 Verilog 包 ⇒ 对 C 源报
     `[error] lint failed`；路由后必须成功且输出 C 渲染结果。
  2. `tpc check <目录>` 曾把目录当文件 ⇒ `[fatal] File not found`；
     目录应递归收集已映射扩展名的源文件（多文件共享一次 check）。
  3. `tpc lint <目录>` 同上；多文件文本输出按文件加标题，`--json` 多文件
     fail-fast（LSP 诊断无文件字段，避免歧义）。

回归守卫（改前绿）：`.v` 的 expand 行为不变。
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parents[2]


def _run(args: list[str]) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "main.py", *args],
        cwd=_ROOT,
        capture_output=True,
        text=True,
        encoding="utf-8",
    )


# ── 1. 管线指令按扩展名选语言包 ───────────────────────────────────────


def test_expand_c_uses_c_grammar(tmp_path: Path) -> None:
    c_file = tmp_path / "t.c"
    c_file.write_text("#define N 3\nint main(void){return N;}\n", encoding="utf-8")
    r = _run(["expand", str(c_file)])
    assert r.returncode == 0, r.stderr
    assert "lint failed" not in r.stderr, r.stderr
    assert "int main" in r.stdout, r.stdout


def test_format_c_does_not_use_verilog_grammar(tmp_path: Path) -> None:
    c_file = tmp_path / "t.c"
    c_file.write_text("int main(void){return 0;}\n", encoding="utf-8")
    r = _run(["format", str(c_file)])
    assert r.returncode == 0, r.stderr
    assert "lint failed" not in r.stderr, r.stderr
    assert "int main" in r.stdout, r.stdout


def test_expand_verilog_unchanged(tmp_path: Path) -> None:
    v_file = tmp_path / "t.v"
    v_file.write_text(
        "`define W 8\nmodule m; wire [`W-1:0] x; endmodule\n", encoding="utf-8"
    )
    r = _run(["expand", str(v_file)])
    assert r.returncode == 0, r.stderr
    assert "module m" in r.stdout, r.stdout


# ── 2. tpc check 目录批处理 ──────────────────────────────────────────


def _two_module_dir(tmp_path: Path) -> Path:
    src = tmp_path / "src"
    (src / "sub").mkdir(parents=True)
    (src / "a.v").write_text("module a; endmodule\n", encoding="utf-8")
    (src / "sub" / "b.v").write_text("module b; endmodule\n", encoding="utf-8")
    return src


def test_check_directory_recurses(tmp_path: Path) -> None:
    r = _run(["check", str(_two_module_dir(tmp_path)), "--json"])
    assert r.returncode == 0, r.stderr
    report = json.loads(r.stdout)
    files = {Path(f["path"]).name for f in report["files"]}
    assert files == {"a.v", "b.v"}, files


def test_check_empty_directory_fails_fast(tmp_path: Path) -> None:
    src = tmp_path / "src"
    src.mkdir()
    (src / "notes.txt").write_text("not source\n", encoding="utf-8")
    r = _run(["check", str(src)])
    assert r.returncode != 0
    assert "没有可识别的源文件" in r.stderr, r.stderr


def test_check_directory_rejects_mixed_languages(tmp_path: Path) -> None:
    src = tmp_path / "src"
    src.mkdir()
    (src / "a.v").write_text("module a; endmodule\n", encoding="utf-8")
    (src / "b.c").write_text("int b(void){return 0;}\n", encoding="utf-8")
    r = _run(["check", str(src)])
    assert r.returncode != 0
    assert "混合语言入口不受支持" in r.stderr, r.stderr


# ── 3. tpc lint 目录批处理 ───────────────────────────────────────────


def test_lint_directory_recurses(tmp_path: Path) -> None:
    src = _two_module_dir(tmp_path)
    r = _run(["lint", str(src)])
    assert r.returncode == 0, r.stderr
    assert "a.v:" in r.stdout, r.stdout
    assert "b.v:" in r.stdout, r.stdout


def test_lint_directory_json_fails_fast(tmp_path: Path) -> None:
    src = _two_module_dir(tmp_path)
    r = _run(["lint", str(src), "--json"])
    assert r.returncode != 0
    assert "多文件 lint 不支持 --json" in r.stderr, r.stderr
