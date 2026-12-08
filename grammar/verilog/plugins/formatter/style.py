"""style.py — formatter 风格参数加载 + 行首缩进量化

从语言包 `[renderer].style` 读取（配置驱动，不硬编码）：
  - indent → indent_width（默认 4；format 与纯渲染同一事实）
  - line_width → max_line_width（默认 100；与 linter ST003 共读同一键）

`max_inline`（Doc IR 行内预算）不是硬行宽，不在此读取。
缺省值保证无配置也可用。`line_indent_width` 是各 pass 共用的行首空白量化
（原先在 `passes/indent.py` / `passes/ifdef.py` 各存一份同体实现）。
"""

from __future__ import annotations


def load_style() -> dict:
    """加载 formatter 风格参数。

    **缩进单一来源 = `renderer.style.indent`**：缩进是语言包的一种布局事实，
    format 与非 format 渲染必须同一个值（D2 判据：临时包 indent=2 时两者同为 2）。
    `renderer.style` 同时是**缩进**与**硬行宽**的单一来源：
      - `indent` → `indent_width`
      - `line_width` → `max_line_width`（linter ST003 也读同一键，不再有
        `[formatter.style]` 的第二份声明）
    `max_inline` 是 Doc IR 行内预算，与硬行宽是不同真相，不合并。
    """
    from core.config_registry import ConfigRegistry

    result = {"indent_width": 4, "max_line_width": 100}
    # 缩进：renderer 布局声明（单一来源；未声明 → 代码默认 4）
    try:
        renderer_style = ConfigRegistry.get("renderer.style")
    except (KeyError, RuntimeError):
        renderer_style = None
    if isinstance(renderer_style, dict):
        if "indent" in renderer_style:
            result["indent_width"] = int(renderer_style["indent"])
        if "line_width" in renderer_style:
            result["max_line_width"] = int(renderer_style["line_width"])
    return result


def line_indent_width(line: str) -> int:
    """行首空白宽度（tab 折 4 空格；遇首个非空白字符即停）。

    formatter 各 pass 共用一份量化：需要级数时用
    `line_indent_width(line) // indent_width`。
    """
    n = 0
    for c in line:
        if c == "\t":
            n += 4
        elif c == " ":
            n += 1
        else:
            break
    return n
