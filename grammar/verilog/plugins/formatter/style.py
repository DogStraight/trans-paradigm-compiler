"""style.py — formatter 风格参数加载 + 行首缩进量化

从语言包 tpc.toml 的 `[formatter.style]` 读取（配置驱动，不硬编码）：
  - indent_width: 缩进空格数（默认 4）
  - max_line_width: 折行阈值（默认 100）

⚠ **键形态是展平后的点键**（`formatter.style.indent_width` /
`formatter.style.max_line_width`）：`ConfigRegistry` 把内联的
`[formatter.style]` 表递归展平，故不存在名为 `formatter.style` 的表键。
早期实现按表键读取 ⇒ `KeyError` 被当成"未声明"、永远取代码默认值——声明形同
死配置（2026-12-08 定性；默认值与声明值恰好相同，故长期未被发现）。文件式声明
（`file/section`）不受支持：那会绕过展平约定，直接 fail-fast（不留双路径）。

缺省值保证无配置也可用（fallback 到代码内默认）。`line_indent_width` 是各
pass 共用的行首空白量化（原先在 `passes/indent.py` / `passes/ifdef.py` 各存
一份同体实现）。
"""

from __future__ import annotations


def load_style() -> dict:
    """加载 formatter 风格参数。

    **缩进单一来源 = `renderer.style.indent`**：缩进是语言包的一种布局事实，
    format 与非 format 渲染必须同一个值（D2 判据：临时包 indent=2 时两者同为 2）。
    `[formatter.style]` 只保留 formatter 独有的折行阈值 `max_line_width`
    （与 renderer 的 `max_inline` 是不同真相：前者是硬折行阈值，后者是 Doc IR
    行内预算）。
    """
    from core.config_registry import ConfigRegistry
    from core.errors import ConfigError

    # 文件式声明（`formatter.style = { file = ..., section = ... }`）会以**表键**
    # 注册，绕过内联展平约定；这里显式拒绝，否则 load 会被静默忽略（等于死配置）。
    try:
        table = ConfigRegistry.get("formatter.style")
    except (KeyError, RuntimeError):
        table = None
    if table is not None:
        raise ConfigError(
            "[formatter.style] 须写成内联表（键展平为 formatter.style.<key>）；"
            "不支持文件式声明（会静默取默认值）"
        )

    result = {"indent_width": 4, "max_line_width": 100}
    # 缩进：renderer 布局声明（单一来源；未声明 → 代码默认 4）
    try:
        renderer_style = ConfigRegistry.get("renderer.style")
    except (KeyError, RuntimeError):
        renderer_style = None
    if isinstance(renderer_style, dict) and "indent" in renderer_style:
        result["indent_width"] = int(renderer_style["indent"])
    # 折行阈值：formatter 私有声明（展平点键；未声明 → 代码默认 100）
    try:
        value = ConfigRegistry.get("formatter.style.max_line_width")
    except (KeyError, RuntimeError):
        pass
    else:
        result["max_line_width"] = int(value)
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
