"""syntax.py — formatter 的文本层语言事实（声明驱动的唯一读取点）

formatter 是纯文本层：按行判断注释、指令、ifdef 块。这些事实语言包里已经声明过，
本模块把它们归一成一个可注入的 `TextStyle`，各 pass 不再写字符字面量：

  - **注释标点**：`[comment].pairs` → `lexer/comment_syntax.py`（与 lexer 同源）；
  - **指令前缀 + 指令名**：`[macro_recognition]` → `preprocessor/macro_shape.py`
    （与 lexer/预处理器同源）。

**注入面**：`format_source`（独立入口）与管线 `format_generated`（经能力键
`build_text_style`）按实际 `rules_dir` 构造并显式传入；直调 pass/扫描器（测试、
嵌入方）未传时取本插件所属语言包的声明（`default_text_style`）——formatter 随包
发布、只服务该包，不是跨语言回退。

条件编译的**语义分组**（哪些指令开 / 中 / 收块）不是声明事实：`directive` 只声明
"哪些名字是指令"，没有分组。故分组词根留在本模块（语言侧语义），**前缀仍取声明**
——换前缀的语言包无需改 formatter。

Doc: grammar/verilog/plugins/formatter/README.md（文本层事实）
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

# 条件编译分组词根（**语义分组，非声明事实**；前缀取 [macro_recognition]）。
# 未在 directive 候选里声明的词根不参与（声明说了才算指令）。
_CONDITIONAL_OPEN = ("ifdef", "ifndef")
_CONDITIONAL_ELSIF = ("elsif",)
_CONDITIONAL_ELSE = ("else",)
_CONDITIONAL_END = ("endif",)

# 缓存键 = rules_dir（纯声明归一，同参结果恒定）
_CACHE: dict[str, "TextStyle"] = {}


@dataclass(frozen=True)
class TextStyle:
    """一种语言的文本层事实（注释标点 + 指令前缀/名字）。

    - `line_starts`：行注释起始标记（全部声明项，如 `//`；c4 这类可有多个）
    - `block_open` / `block_close`：成对块注释定界符（未声明 → None）
    - `directive_prefix`：指令前缀文本（未声明宏形态 → ""）
    - `directive_names`：指令名字（已去前缀，如 `define`/`ifdef`）
    """

    line_starts: tuple[str, ...]
    block_open: str | None
    block_close: str | None
    directive_prefix: str
    directive_names: tuple[str, ...]

    @property
    def line_comment(self) -> str | None:
        """书写用行注释起始标记（未声明行注释 → None）。"""
        return self.line_starts[0] if self.line_starts else None

    @property
    def comment_starts(self) -> tuple[str, ...]:
        """行首可能是注释的全部标记（行注释起始 + 块注释开/闭）。"""
        marks = list(self.line_starts)
        for mark in (self.block_open, self.block_close):
            if mark:
                marks.append(mark)
        return tuple(marks)

    def starts_comment(self, text: str) -> bool:
        """行首（去缩进后）是注释标记？"""
        return any(text.startswith(mark) for mark in self.comment_starts)

    def is_comment_token(self, token: str) -> bool:
        """整段注释 token？（column_align 把注释整段切成一个 token）"""
        return any(token.startswith(mark) for mark in self.comment_starts)

    def line_comment_prefix(self, text: str) -> str | None:
        """`text` 命中的行注释起始（多条声明时返回**命中的那条**）。"""
        return next((mark for mark in self.line_starts if text.startswith(mark)), None)

    def has_line_comment(self, text: str) -> bool:
        """行内是否含行注释起始（`// note` 与 `code // note` 都算）。"""
        return any(mark in text for mark in self.line_starts)

    def starts_directive(self, text: str) -> bool:
        """行首（去缩进后）是宏/指令前缀？（未声明前缀 → 恒 False）"""
        return bool(self.directive_prefix) and text.startswith(self.directive_prefix)

    def directive(self, name: str) -> str:
        """指令名 → 完整指令文本（前缀 + 名字）。"""
        return f"{self.directive_prefix}{name}"

    def declared(self, roots: tuple[str, ...]) -> tuple[str, ...]:
        """词根 → 声明的完整指令文本（未声明前缀 / 未在候选里 → 不出现）。"""
        if not self.directive_prefix:
            return ()
        return tuple(self.directive(r) for r in roots if r in self.directive_names)

    @property
    def conditional_open(self) -> tuple[str, ...]:
        """条件块开指令（`ifdef`/`ifndef`）。"""
        return self.declared(_CONDITIONAL_OPEN)

    @property
    def conditional_elsif(self) -> tuple[str, ...]:
        """条件块分支指令（`elsif`）。"""
        return self.declared(_CONDITIONAL_ELSIF)

    @property
    def conditional_else(self) -> tuple[str, ...]:
        """条件块 else 指令。"""
        return self.declared(_CONDITIONAL_ELSE)

    @property
    def conditional_end(self) -> tuple[str, ...]:
        """条件块收块指令（`endif`）。"""
        return self.declared(_CONDITIONAL_END)

    @property
    def conditional_directives(self) -> tuple[str, ...]:
        """条件编译家族全部指令（开/中/收；缩进与配对扫描用）。"""
        return (
            self.conditional_open
            + self.conditional_elsif
            + self.conditional_else
            + self.conditional_end
        )


def load_text_style(rules_dir: str) -> TextStyle:
    """按语言包构造 `TextStyle`（缓存；注释与宏形态各取同源加载器）。

    与 lexer 同源：注释走 `load_comment_syntax`，指令走 `load_macro_shapes`
    ——都按 `rules_dir` 自包含解析，不依赖最后一次 `load_all`。
    """
    cached = _CACHE.get(rules_dir)
    if cached is None:
        cached = _build(rules_dir)
        _CACHE[rules_dir] = cached
    return cached


def default_text_style() -> TextStyle:
    """本插件所属语言包的 `TextStyle`（直调 pass/扫描器未显式传时的默认）。

    formatter 随包发布、只服务该包，所以"默认 = 本包声明"，不是跨语言回退；
    生产路径（`format_source` / 管线 `format_generated`）总是按实际
    `rules_dir` 显式注入。
    """
    return load_text_style(str(_bundled_rules_dir()))


def _bundled_rules_dir() -> Path:
    """`.../grammar/<lang>/plugins/formatter/syntax.py` → `.../grammar/<lang>`。"""
    return Path(__file__).resolve().parents[2]


def _build(rules_dir: str) -> TextStyle:
    """两个声明加载器 → `TextStyle`（未声明的面留空，不静默编造标点）。"""
    from lexer.comment_syntax import load_comment_syntax
    from preprocessor.macro_shape import (
        KIND_DIRECTIVE,
        load_macro_shapes,
        macro_keywords,
    )

    comments = load_comment_syntax(rules_dir)
    directive = load_macro_shapes(rules_dir=rules_dir).get(KIND_DIRECTIVE)
    return TextStyle(
        line_starts=comments.line_starts,
        block_open=comments.block_open,
        block_close=comments.block_close,
        directive_prefix=directive.prefix if directive is not None else "",
        directive_names=(
            macro_keywords(directive) if directive is not None else ()
        ),
    )
