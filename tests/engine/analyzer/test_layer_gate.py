"""验证分层（TODO §3.3）：postpass 声明 `layer`，按启用集裁剪精化。

判据（改前红）：
  1. 启用集全是 tree 层 → `check` 不调用精化（Elaborator.run 计数 = 0）；
  2. 任一 design 层 → 精化被调用；
  3. 未知 layer 声明 fail-fast。
"""

from __future__ import annotations

from pathlib import Path

import pytest

from analyzer.checker import ProjectChecker

_SRC = "module m (input wire clk_i, output wire q_o);\n    assign q_o = clk_i;\nendmodule\n"


def _run(tmp_path: Path, monkeypatch, decls: list[dict]) -> list[str]:
    calls: list[str] = []
    import analyzer.checker as checker_mod

    orig_run = checker_mod.Elaborator.run

    def counting_run(self, *a, **kw):
        calls.append("elaborate")
        return orig_run(self, *a, **kw)

    monkeypatch.setattr(checker_mod.Elaborator, "run", counting_run)
    import core.plugin_loader as pl

    monkeypatch.setattr(pl, "get_analyzer_postpass_decls", lambda: decls)
    src = tmp_path / "t.sv"
    src.write_text(_SRC, encoding="utf-8")
    checker = ProjectChecker(rules_dir="grammar/verilog")
    res = checker.check(str(src))
    assert res["files"], res
    return calls


def test_tree_only_skips_elaboration(tmp_path, monkeypatch):
    decls = [
        {"name": "t.py:noop", "fn": lambda analyzer, ctx: None,
         "produces": [], "requires": [], "ast_optional": False, "layer": "tree"},
    ]
    assert _run(tmp_path, monkeypatch, decls) == []


def test_design_layer_runs_elaboration(tmp_path, monkeypatch):
    decls = [
        {"name": "d.py:noop", "fn": lambda analyzer, ctx: None,
         "produces": [], "requires": [], "ast_optional": False, "layer": "cross_file"},
    ]
    assert _run(tmp_path, monkeypatch, decls) != []


def test_unknown_layer_fails_fast(tmp_path):
    from core.plugin_loader import _load_postpasses

    (tmp_path / "p.py").write_text("def f(a, c):\n    return None\n", encoding="utf-8")
    with pytest.raises(ValueError, match="layer"):
        _load_postpasses(str(tmp_path), [{"run": "p.py:f", "layer": "builtin"}])
