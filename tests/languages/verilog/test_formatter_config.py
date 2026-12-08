"""formatter 品类配置——配置驱动回归测试。

品类定义外部化到语言包 tpc.toml（[[formatter.categories]]），
build_engine 从 ConfigRegistry 读取，fallback 到代码内 DEFAULT_CATEGORIES。
"""

import os
import shutil
from pathlib import Path

import pytest

pytestmark = pytest.mark.usefixtures("config_loaded")


def test_categories_loaded_from_config():
    """tpc.toml 的 [[formatter.categories]] 被 ConfigRegistry 注册。"""
    from core.config_registry import ConfigRegistry
    cats = ConfigRegistry.get("formatter.categories")
    assert isinstance(cats, list) and cats
    names = {c.get("name") for c in cats}
    expected = {
        "port_dir", "declaration", "parameter", "assignment",
        "genvar_integer", "function", "task",
    }
    assert expected <= names, f"配置品类缺失: {expected - names}"


def test_categories_have_matchers():
    """每个品类都有 matcher（first_token 驱动匹配）。"""
    from core.config_registry import ConfigRegistry
    cats = ConfigRegistry.get("formatter.categories")
    for c in cats:
        matcher = c.get("matcher", {})
        assert matcher.get("first_token"), f"品类 {c.get('name')} 缺 first_token matcher"


def test_build_engine_uses_config():
    """build_engine 从配置构建：indent → 品类 → inst_port → wrap。"""
    from grammar.verilog.plugins.formatter import build_engine
    eng = build_engine()
    names = [p.name for p in eng._passes]
    assert names[0] == "indent"
    assert "port_dir" in names
    assert "declaration" in names
    assert "inst_port" in names
    assert names[-1] == "wrap"  # 折行最后：拆行改变行数，无后续 pass 依赖


def test_explicit_categories_override():
    """显式传入 categories 优先于配置。"""
    from grammar.verilog.plugins.formatter import build_engine
    eng = build_engine(categories=[{"name": "custom", "matcher": {"first_token": ["foo"]}}])
    names = [p.name for p in eng._passes]
    assert "custom" in names
    assert "port_dir" not in names


def test_default_matches_config():
    """DEFAULT_CATEGORIES（代码内默认）与配置品类内容一致（防漂移）。"""
    from grammar.verilog.plugins.formatter import DEFAULT_CATEGORIES
    from core.config_registry import ConfigRegistry
    cfg = ConfigRegistry.get("formatter.categories")
    cfg_normalized = [
        {
            "name": c["name"],
            "enabled": c.get("enabled", True),
            "matcher": c.get("matcher", {}),
        }
        for c in cfg
    ]
    default_normalized = [
        {
            "name": c["name"],
            "enabled": c.get("enabled", True),
            "matcher": c.get("matcher", {}),
        }
        for c in DEFAULT_CATEGORIES
    ]
    assert cfg_normalized == default_normalized


def test_format_source_no_trailing_whitespace():
    """format_source 输出无行尾尾随空格（对齐冗余清理）。"""
    from core.define import DEFAULT_RULES_DIR
    from grammar.verilog.plugins.formatter import format_source
    src = "module m;\n    reg [31:0] a;\n    reg [31:0] bcd;\n    assign x = a;\nendmodule\n"
    out = format_source(src, DEFAULT_RULES_DIR)
    assert not any(l != l.rstrip() for l in out.split("\n"))
    # token 不丢
    def norm(s):
        return "".join("".join(l.split()) for l in s.splitlines())
    assert norm(out) == norm(src)


def test_style_loaded_from_config():
    """缩进与硬行宽都来自 renderer.style（indent / line_width，单一来源）。"""
    from core.config_registry import ConfigRegistry
    from grammar.verilog.plugins.formatter.style import load_style
    style = load_style()
    renderer_style = ConfigRegistry.get("renderer.style")
    assert style["indent_width"] == renderer_style["indent"]
    assert style["max_line_width"] == renderer_style["line_width"]


def test_style_single_source_drives_format(tmp_path):
    """临时包：renderer indent=2 + 折行 60 ⇒ format 输出缩进 2、按 60 折行。

    区分力：旧实现按 `formatter.style` 表键读取（实际被展平成点键）⇒ 永远取
    代码默认 4/100，本测试红；缩进改前也只看 `formatter.style.indent_width`，
    `renderer.style.indent` 不承重。
    """
    from core.config_registry import ConfigRegistry
    from core.define import DEFAULT_RULES_DIR
    from grammar.verilog.plugins.formatter import format_source
    from grammar.verilog.plugins.formatter.style import load_style

    repo = Path(__file__).resolve().parents[3]
    pack = tmp_path / "verilog"
    shutil.copytree(repo / "grammar" / "verilog", pack)
    style_toml = pack / "base" / "_style.toml"
    style_text = style_toml.read_text(encoding="utf-8")
    style_text = style_text.replace("indent = 4", "indent = 2")
    style_text = style_text.replace("line_width = 100", "line_width = 60")
    style_toml.write_text(style_text, encoding="utf-8")
    src = (
        "module m(input clk, input [7:0] a, output reg [7:0] q);\n"
        "wire [7:0] sum;\n"
        "assign sum = a + 8'h01 + 8'h02 + 8'h03 + 8'h04 + 8'h05 + 8'h06 + 8'h07 + 8'h08;\n"
        "always @(posedge clk) begin\n"
        "if (a[0]) begin\n"
        "q <= sum;\n"
        "end else begin\n"
        "q <= 8'h00;\n"
        "end\n"
        "end\n"
        "endmodule\n"
    )
    try:
        out = format_source(src, str(pack))
        style = load_style()
        assert style["indent_width"] == 2
        assert style["max_line_width"] == 60
        q_line = next(ln for ln in out.splitlines() if "q <= sum;" in ln)
        assert len(q_line) - len(q_line.lstrip()) == 6, out
        assert max(len(ln) for ln in out.splitlines()) <= 60, out
        # 同一 line_width 也是 ST003 的来源（formatter 与 linter 共读一处）
        from linter.scanner import LinterScanner

        scanner = LinterScanner(
            rules_dir=str(pack), ext_dirs=[os.path.join(str(pack), "plugins")]
        )
        assert "ST003" in [d.code for d in scanner.scan(src)], out
    finally:
        ConfigRegistry.load_language(
            DEFAULT_RULES_DIR,
            plugins_dir=os.path.join(DEFAULT_RULES_DIR, "plugins"),
        )


def test_wrap_config_flat_keys_drive_penalties(tmp_path):
    """临时包：`[formatter.wrap]` 的展平点键真正被读（旧实现读父表 → 永远默认）。"""
    from core.config_registry import ConfigRegistry
    from core.define import DEFAULT_RULES_DIR
    from grammar.verilog.plugins.formatter.passes.wrap import _load_wrap_config

    repo = Path(__file__).resolve().parents[3]
    pack = tmp_path / "verilog"
    shutil.copytree(repo / "grammar" / "verilog", pack)
    tpc = pack / "plugins" / "formatter" / "tpc.toml"
    text = tpc.read_text(encoding="utf-8")
    text = text.replace("over_column_penalty = 10", "over_column_penalty = 999")
    text = text.replace("comma = 1", "comma = 7")
    tpc.write_text(text, encoding="utf-8")
    try:
        ConfigRegistry.load_all(
            str(pack), plugins_dir=os.path.join(str(pack), "plugins")
        )
        penalties, over = _load_wrap_config()
        assert over == 999, over
        assert penalties["comma"] == 7, penalties
        assert penalties["logic"] == 10, penalties  # 未改的键保持默认
    finally:
        ConfigRegistry.load_language(
            DEFAULT_RULES_DIR,
            plugins_dir=os.path.join(DEFAULT_RULES_DIR, "plugins"),
        )


def test_style_drives_indent_width(monkeypatch):
    """indent_width 配置驱动缩进宽度（build_engine 传参给 indent pass）。"""
    from grammar.verilog.plugins.formatter import build_engine
    from grammar.verilog.plugins.formatter import style as style_mod
    from grammar.verilog.plugins.formatter.boundary import LineContext

    # monkeypatch style.load_style 返回 indent_width=2（build_engine 内 from .style import）
    monkeypatch.setattr(style_mod, "load_style", lambda: {"indent_width": 2, "max_line_width": 100})

    eng = build_engine([])
    # 构造简单输入：module + 一级嵌套
    lines = ["module m;", "begin", "end", "endmodule"]
    ctxs = [
        LineContext(line_number=1, text="module m;", scope_depth=0),
        LineContext(line_number=2, text="begin", scope_depth=1),
        LineContext(line_number=3, text="end", scope_depth=0),
        LineContext(line_number=4, text="endmodule", scope_depth=0),
    ]
    out = eng.run(lines, ctxs)
    # begin 应缩进 2（indent_width=2 生效）
    assert out[1] == "  begin", f"indent_width=2 未生效: {out[1]!r}"
