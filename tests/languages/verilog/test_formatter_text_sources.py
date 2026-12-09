"""formatter 文本层事实的单一来源（T4-D5a）。

formatter 是纯文本层：注释标点、指令前缀/名字在语言包里已声明
（`[comment]` / `[macro_recognition]`），`syntax.py` 是唯一读取点。
本测试锁三件事：

1. **声明驱动**：临时包改声明（新增行注释 `##` / 换指令前缀 `$`）→
   formatter 跟随（改前按 `//`、反引号硬编码，两条都红）。
2. **静态门禁**：formatter 包代码里不得出现声明过的注释/指令字面量
   （改前 17 处，本测试红；改后绿，防复发）。
3. 声明面为空时门禁**不许假绿**（fail-closed）。
"""

from __future__ import annotations

import ast
import os
import shutil
from pathlib import Path

_REPO = Path(__file__).resolve().parents[3]
_PACK = _REPO / "grammar" / "verilog"
_FORMATTER = _PACK / "plugins" / "formatter"

_DOC_OWNERS = (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)


def _restore_default_config() -> None:
    from core.config_registry import ConfigRegistry
    from core.define import DEFAULT_RULES_DIR

    ConfigRegistry.load_language(
        DEFAULT_RULES_DIR,
        plugins_dir=os.path.join(DEFAULT_RULES_DIR, "plugins"),
    )


def _copy_pack(tmp_path: Path) -> Path:
    pack = tmp_path / "verilog"
    shutil.copytree(_PACK, pack)
    return pack


def _declared_spellings(style) -> set[str]:
    """语言包声明过的文本标点（注释标记 + 指令前缀 + 完整指令文本）。"""
    spellings = set(style.line_starts)
    for mark in (style.block_open, style.block_close, style.directive_prefix):
        if mark:
            spellings.add(mark)
    spellings.update(style.directive(name) for name in style.directive_names)
    return spellings


def test_text_style_reads_declared_spellings():
    """TextStyle 的字段 = 两个声明加载器的输出（同源，不另存一份）。"""
    from lexer.comment_syntax import load_comment_syntax
    from preprocessor.macro_shape import (
        KIND_DIRECTIVE,
        load_macro_shapes,
        macro_keywords,
    )

    from grammar.verilog.plugins.formatter.syntax import load_text_style

    style = load_text_style(str(_PACK))
    comments = load_comment_syntax(str(_PACK))
    directive = load_macro_shapes(rules_dir=str(_PACK))[KIND_DIRECTIVE]

    assert style.line_starts == comments.line_starts
    assert style.block_open == comments.block_open
    assert style.block_close == comments.block_close
    assert style.directive_prefix == directive.prefix
    assert style.directive_names == macro_keywords(directive)


def test_line_comment_from_declaration_drives_wrap(tmp_path):
    """临时包新增行注释 `##` ⇒ wrap_comments 按 `## ` 折行。

    区分力：改前 wrap_comments 只认字面量 `//` ⇒ `##` 注释不折（单行），本测试红。
    """
    from core.config_registry import ConfigRegistry
    from grammar.verilog.plugins.formatter import format_source

    pack = _copy_pack(tmp_path)
    lexer_toml = pack / "base" / "_lexer.toml"
    text = lexer_toml.read_text(encoding="utf-8")
    old = '[["//", "\\n", "line"], ["/*", "*/", "block"]]'
    new = '[["//", "\\n", "line"], ["/*", "*/", "block"], ["##", "\\n", "line"]]'
    assert old in text, "词法声明形态变了，测试需更新"
    lexer_toml.write_text(text.replace(old, new), encoding="utf-8")

    tpc = pack / "plugins" / "formatter" / "tpc.toml"
    cfg = tpc.read_text(encoding="utf-8")
    cfg = cfg.replace(
        "[formatter.wrap_comments]\nenabled = false",
        "[formatter.wrap_comments]\nenabled = true",
    )
    assert "enabled = true" in cfg, "wrap_comments 开关声明变了"
    tpc.write_text(cfg, encoding="utf-8")

    long_comment = "## " + " ".join(["lorem"] * 30)
    src = f"module m;\n{long_comment}\nendmodule\n"
    try:
        out = format_source(src, str(pack))
    finally:
        ConfigRegistry.load_language(
            str(_PACK), plugins_dir=os.path.join(str(_PACK), "plugins")
        )
    folded = [ln.lstrip() for ln in out.splitlines() if ln.lstrip().startswith("## ")]
    assert len(folded) > 1, f"`##` 注释未按声明折行（改前只认 `//`）:\n{out}"
    assert all(ln.startswith("## ") for ln in folded), out


def test_directive_prefix_from_declaration_drives_scan(tmp_path):
    """临时包把指令前缀换成 `$` ⇒ `$ifdef` 是指令行、反引号行不是。

    区分力：改前 boundary 按字面量反引号判指令 ⇒ 结论相反，本测试红。
    """
    from core.config_registry import ConfigRegistry
    from core.define import GrammarRulesRegister
    from grammar.verilog.plugins.formatter.boundary import BoundaryScanner
    from grammar.verilog.plugins.formatter.syntax import load_text_style
    from lexer import Lexer
    from parser import setup_grammar

    pack = _copy_pack(tmp_path)
    macro_toml = pack / "base" / "_macro.toml"
    text = macro_toml.read_text(encoding="utf-8")
    old = 'shape = "symbol.base.backtick,name"'
    assert old in text, "宏形态声明变了，测试需更新"
    macro_toml.write_text(
        text.replace(old, 'shape = "symbol.base.dollar,name"'), encoding="utf-8"
    )

    try:
        ConfigRegistry.load_all(
            str(pack), plugins_dir=os.path.join(str(pack), "plugins")
        )
        rules = setup_grammar(str(pack), GrammarRulesRegister.get_default())
        lexer = Lexer(rules_dir=str(pack))
        scanner = BoundaryScanner(rules, lexer, style=load_text_style(str(pack)))
        contexts = scanner.scan("$ifdef A\n`ifdef B\n")
    finally:
        _restore_default_config()
    assert [c.is_directive for c in contexts[:2]] == [True, False], [
        (c.text, c.is_directive) for c in contexts
    ]


def _docstring_constants(tree: ast.AST) -> set[int]:
    """docstring 的 Constant 节点 id（文档举例不算硬编码）。"""
    out: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, _DOC_OWNERS) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
                out.add(id(first.value))
    return out


def test_formatter_code_has_no_declared_text_literals():
    """静态门禁：formatter 代码不得写声明过的注释标记/指令文本。

    判据区分力：改前 boundary/wrap/column_align 等 17 处字面量，本测试红；
    改后绿。声明面为空 ⇒ 直接失败（不许"零字面量可查"式假绿）。
    """
    from grammar.verilog.plugins.formatter.syntax import load_text_style

    spellings = _declared_spellings(load_text_style(str(_PACK)))
    assert spellings, "语言包声明面为空 ⇒ 本门禁会假绿"

    offenders: list[str] = []
    for path in sorted(_FORMATTER.rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        docstrings = _docstring_constants(tree)
        for node in ast.walk(tree):
            if not isinstance(node, ast.Constant) or not isinstance(node.value, str):
                continue
            if id(node) in docstrings:
                continue
            if node.value in spellings:
                rel = path.relative_to(_FORMATTER)
                offenders.append(f"{rel}:{node.lineno}: {node.value!r}")
    assert not offenders, (
        "formatter 写了语言包声明过的文本标点（应取 syntax.py 的 TextStyle）：\n"
        + "\n".join(offenders)
    )
