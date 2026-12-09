"""wrap_comments.py — 超长注释折行 pass

把超过 max_line_width 的纯行注释按词折成多行（VeriGood wrapComment 借鉴）。
续行保留同一注释起始（注释语义：每行都是独立注释，可读性不破坏）。

安全：
  - 只折纯注释行（行首 = 声明的行注释起始），不碰行内注释
    （`code // comment`——折了破坏代码行）
  - 幂等：折出的行 ≤ max_len 不再折
  - 不折 URL/长词（单词超宽保留，防拆断链接/数字）

注释起始取自 `syntax.py` 的 `TextStyle`（语言包 `[comment]` 声明），本模块不写字面量。

此 pass 默认**不启用**（破坏性最小原则）——由 [formatter.wrap_comments].enabled 控制。
"""

from __future__ import annotations

from ..syntax import TextStyle, default_text_style


def _wrap_comment_line(line: str, max_len: int, style: TextStyle) -> list[str]:
    """折单条行注释 → 多行（每行 `起始 + 空格` 前缀）。"""
    s = line.lstrip()
    # 多行注释起始时保留命中那条（不把 `##` 注释改写成 `//`）
    comment = style.line_comment_prefix(s)
    if comment is None:
        return [line]
    lead = line[: len(line) - len(s)]
    # 前缀长度计入：注释起始 + 一个空格之后是文本
    prefix = lead + comment + " "
    text = s[len(comment):].lstrip()
    if len(line) <= max_len or not text:
        return [line]

    words = text.split()
    out: list[str] = []
    cur = ""
    for w in words:
        trial = (cur + " " + w).strip() if cur else w
        if len(prefix) + len(trial) > max_len:
            if cur:
                out.append(prefix + cur.strip())
            cur = w
        else:
            cur = trial
    if cur:
        out.append(prefix + cur.strip())
    return out if out else [line]


def run_wrap_comments(
    lines: list[str], max_width: int = 100, style: TextStyle | None = None
) -> list[str]:
    """折所有超宽纯注释行（行内注释/非注释不碰）；style 未传 → 本包声明。"""
    style = style or default_text_style()
    result: list[str] = []
    for line in lines:
        result.extend(_wrap_comment_line(line, max_width, style))
    return result
