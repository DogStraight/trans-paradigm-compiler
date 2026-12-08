"""宏定义的**形式化语法**检查（linter 阶段，AST 前）。

作者定调（2026-10-17）：形式化语法错误走 linter（AST 前），语义级走 check 插件族。
本文件判据 = 每类非法形态给**带位置**的 blocking 诊断；合法形态零误报；
**语言包声明 `[macro_syntax]` 段才启用**（verilog 未声明 ⇒ 不跑，A/B 零变化）。
"""
import re
import shutil
import tomllib
from pathlib import Path

import pytest

from core.define import DEFAULT_RULES_DIR
from linter import macro_syntax as macro_syntax_mod
from linter.macro_syntax import MacroSyntax, load_macro_syntax, macro_syntax_diagnostics


@pytest.fixture
def c_lang(config_loaded):
    """切到 C 语言包（`_macro.toml` 声明了 `[macro_syntax]`），用完切回默认包。"""
    del config_loaded
    from core.config_registry import ConfigRegistry

    ConfigRegistry.load_language("grammar/c", plugins_dir="grammar/c/plugins")
    try:
        yield
    finally:
        ConfigRegistry.load_language(
            DEFAULT_RULES_DIR, plugins_dir="grammar/verilog/plugins"
        )


@pytest.mark.parametrize(
    "src,code",
    [
        ("#define\n", "macro-name"),
        ("#define F(a,) a\n", "macro-param"),
        ("#define F(,a) a\n", "macro-param"),
        ("#define F(a b) a\n", "macro-param"),
        ("#define F(a,a) a\n", "macro-param"),
        ("#define F(...,a) a\n", "macro-param"),
        ("#define F(...) # ...\n", "macro-body"),
        ("#define S(x) # y\n", "macro-body"),
        ("#define P(x) ## x\n", "macro-body"),
        ("#define Q(x) x ##\n", "macro-body"),
    ],
)
def test_illegal_forms_reported_with_position(c_lang, src, code):
    """非法形态 ⇒ 对应码的 blocking 诊断，位置锚在定义所在行。"""
    diags = macro_syntax_diagnostics(src, "grammar/c")
    assert diags, f"应报诊断：{src!r}"
    assert diags[0].code == code, (src, [d.code for d in diags])
    assert diags[0].blocking
    assert diags[0].message
    assert diags[0].range[0].line == 0


@pytest.mark.parametrize(
    "src",
    [
        "#define X 1\n",
        "#define F(a, b) a + b\n",
        "#define V(...) __VA_ARGS__\n",
        "#define S(x) #x\n",
        "#define P(x, y) x ## y\n",
        "#define E() 1\n",
        "#define F(a) a\n",
    ],
)
def test_legal_forms_no_false_positive(c_lang, src):
    """合法形态零误报。"""
    assert macro_syntax_diagnostics(src, "grammar/c") == []


def test_declaration_face_is_source_of_the_check(config_loaded):
    """机制判据：C 声明了 `[macro_syntax]`（含变参占位），verilog 未声明 ⇒ 不启用。"""
    del config_loaded
    c_decl = load_macro_syntax("grammar/c")
    assert c_decl is not None and c_decl.variadic_marker == "..."
    assert load_macro_syntax(DEFAULT_RULES_DIR) is None


def test_verilog_not_check(config_loaded):
    """verilog 未声明 `[macro_syntax]` ⇒ 不跑（不把 C 的宏定义语法套到别的语言）。"""
    del config_loaded
    assert macro_syntax_diagnostics("`define F(a,) a\n", DEFAULT_RULES_DIR) == []


def test_variadic_marker_declaration_drives_check(c_lang, monkeypatch):
    """同一份源码：声明了变参占位 ⇒ 合法；未声明 ⇒ `...` 是非法形参项。"""
    src = "#define V(...) __VA_ARGS__\n"
    assert macro_syntax_diagnostics(src, "grammar/c") == []
    monkeypatch.setattr(
        macro_syntax_mod, "load_macro_syntax", lambda *_a, **_kw: MacroSyntax()
    )
    diags = macro_syntax_diagnostics(src, "grammar/c")
    assert [d.code for d in diags] == ["macro-param"]


def test_scanner_wires_blocking_diagnostic(c_lang):
    """linter 阶段（`LinterScanner.scan`）确实产出该诊断（用户可见、blocking）。"""
    from linter.scanner import LinterScanner

    scanner = LinterScanner(rules_dir="grammar/c", ext_dirs=["grammar/c/plugins"])
    diags = scanner.scan("#define F(a,) a\nint x;\n")
    hits = [d for d in diags if d.code == "macro-param" and d.blocking]
    assert hits, [d.code for d in diags]


def test_check_family_is_mounted_under_linter_section(tmp_path, config_loaded):
    """挂载判据：启用面 = tpc.toml 的 `[linter] macro_syntax`，不是预处理器宏配置。

    反例构造：复制 C 包、删掉 tpc.toml 的 `[linter]` 段——`[preprocessor] macro_config`
    所引的 `base/_macro.toml` 里 `[macro_syntax]` 段仍在（本测试先断言这一点）。
    本检查必须**不启用**；旧实现从宏配置读该段，会在同一副本上仍然启用 ⇒ 判据有区分力。
    """
    del config_loaded
    repo = Path(__file__).resolve().parents[3]
    full = tmp_path / "c_full"
    shutil.copytree(str(repo / "grammar" / "c"), full)
    # 正例：原样副本（声明面完整）→ 启用
    declared = load_macro_syntax(str(full))
    assert declared is not None and declared.variadic_marker == "..."
    # 反例：同一副本删掉 [linter] 段（宏配置里的 [macro_syntax] 段仍在）
    stripped_pack = tmp_path / "c_no_linter"
    shutil.copytree(str(repo / "grammar" / "c"), stripped_pack)
    tpc = stripped_pack / "tpc.toml"
    text = tpc.read_text(encoding="utf-8")
    stripped = re.sub(r"^\[linter\]\n(?:.*\n)*?(?=^\[)", "", text, flags=re.MULTILINE)
    assert stripped != text and "linter" not in tomllib.loads(stripped)
    tpc.write_text(stripped, encoding="utf-8")
    assert "[macro_syntax]" in (
        stripped_pack / "base" / "_macro.toml"
    ).read_text(encoding="utf-8")
    assert load_macro_syntax(str(stripped_pack)) is None
