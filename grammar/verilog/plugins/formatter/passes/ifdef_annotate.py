"""ifdef_annotate.py — 条件编译指令注释标注 pass

给 `` `else `` / `` `endif `` 补配对宏名注释（VeriGood 借鉴）：
    `ifdef FEATURE_A
      wire a;
    `else // FEATURE_A        ← 补
      wire b;
    `endif // FEATURE_A       ← 补

纯文本栈跟踪（通用算法，非语言知识）：
  - `` `ifdef/`ifndef `` → push 宏名
  - `` `elsif `` → 栈顶替换（条件变化，沿用当前宏名）
  - `` `else `` → 补 `` `else // NAME ``（栈顶）
  - `` `endif `` → pop 并补 `` `endif // NAME ``

拼写（指令文本 + 注释起始）取自 `syntax.py` 的 `TextStyle`，本模块不写字面量：
条件指令的**语义分组**（开/中/收）在 syntax.py，指令文本与前缀仍来自语言包声明。

安全：只改指令行（不碰 token），已有注释不重复（`` `else // 已有 `` 保留）；
只标注"配对明确的"——空栈（孤 `else/`endif`）不补。
"""

from __future__ import annotations

from typing import Sequence

from ..syntax import TextStyle, default_text_style


def _strip_line_comment(text: str, style: TextStyle) -> str:
    """去掉行注释起始之后的内容（`ifdef FOO // c` 的宏名只看 FOO）。"""
    cut = len(text)
    for mark in style.line_starts:
        idx = text.find(mark)
        if 0 <= idx < cut:
            cut = idx
    return text[:cut].strip()


def _match_directive(s: str, style: TextStyle) -> str | None:
    """行首命中的条件指令文本（长匹配优先，防一个词是另一个的前缀）。"""
    for kw in sorted(style.conditional_directives, key=len, reverse=True):
        if s.startswith(kw):
            return kw
    return None


def _extract_name(s: str, kw: str, style: TextStyle) -> str | None:
    """从 `` `ifdef NAME `` / `` `elsif NAME `` 提取宏名（注释之后不算）。"""
    rest = _strip_line_comment(s[len(kw):].strip(), style)
    words = rest.split()
    return words[0] if words else None


def _annotate_endif(
    line: str, s: str, leading: str, stack: list[str], kw: str, style: TextStyle
) -> str:
    """`` `endif ``：pop 栈顶并补配对宏名（已有注释/空栈 → 原样）。"""
    name = stack.pop() if stack else None
    comment = style.line_comment
    if name and comment and not style.has_line_comment(s):
        return f"{leading}{kw} {comment} {name}"
    return line


def _annotate_elsif(
    line: str, s: str, leading: str, kw: str, style: TextStyle
) -> str:
    """`` `elsif ``：补自身条件名（`` `elsif B `` → 尾补 `` // B ``）。"""
    comment = style.line_comment
    if comment is None or style.has_line_comment(s):
        return line
    name = _extract_name(s, kw, style)
    if not name:
        return line
    return f"{leading}{kw} {name} {comment} {name}"


def _annotate_else(
    line: str, s: str, leading: str, stack: list[str], kw: str, style: TextStyle
) -> str:
    """`` `else ``：沿用栈顶宏名（条件分支仍是同一个 ifdef 块）。"""
    name = stack[-1] if stack else None
    comment = style.line_comment
    if name and comment and not style.has_line_comment(s):
        return f"{leading}{kw} {comment} {name}"
    return line


def run_ifdef_annotate(
    lines: Sequence[str], style: TextStyle | None = None
) -> list[str]:
    """给 `` `else `` / `` `endif `` 补配对宏名注释（幂等：已有注释不重复）。

    style：指令/注释拼写（未传 → 本包声明，见 `syntax.py`）。
    """
    style = style or default_text_style()
    stack: list[str] = []
    result: list[str] = []
    for line in lines:
        s = line.lstrip()
        leading = line[: len(line) - len(s)]
        kw = _match_directive(s, style)
        if kw is None:
            result.append(line)
        elif kw in style.conditional_open:
            name = _extract_name(s, kw, style)
            if name:
                stack.append(name)
            result.append(line)
        elif kw in style.conditional_end:
            result.append(_annotate_endif(line, s, leading, stack, kw, style))
        elif kw in style.conditional_elsif:
            result.append(_annotate_elsif(line, s, leading, kw, style))
        else:  # conditional_else（_match_directive 只返回条件家族）
            result.append(_annotate_else(line, s, leading, stack, kw, style))
    return result
