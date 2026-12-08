"""schema.py — 布局表达式 schema 校验（块 6：renderer layout schema）。

背景（`renderer/renderer_architecture.md` 缺口 5）：未知原语键/`when` 形态已
fail-fast（2026-09-25），但**逐原语类型/取值**仍会静默降级（`{ref = 1}` 会在
`getattr(node, 1)` 处报 TypeError；`{soft = "x"}` 被当真值；`{intent = "bogus"}`
静默返回 None）。本模块在**布局加载期**（`Renderer.__init__`）递归校验：

- 每个原语只接受已声明的参数键；**类型不符 → ConfigError**（带位置与期望/实得）；
- `intent` 的取值与各意图参数按意图校验（未知意图 fail-fast）；
- `line` 元素支持三态换行字典（`soft`/`break`/`hard_break` + `indent`）或嵌套表达式；
- 递归检查 `group`/`fill`/`line`/`opt`/`align.doc`/`when.then|else`。

边界：**不拒绝"合法原语表外多出来的键"**——布局 TOML 允许在 `[Node.renderer]`
里携带非表达式配置（`body`/`override` 等），只在表达式递归面校验；未知原语键
仍由 `eval_expr` 报错。校验在加载期做一次，不进渲染热路径。

Doc: renderer/renderer_architecture.md（缺口 5）
"""

from __future__ import annotations

from typing import Any, Callable

from core.errors import ConfigError

# 参数类型用 Python 类型/哨兵表达（不写字面量类型名——避免命中语言关键字词表）
_STR = str
_INT = int
_BOOL = bool
_LIST = list
_DICT = dict
_ITEMS = (str, list)
_TRUTHY = (bool, int)
_EXPR = object()

_SPECS: dict[str, dict[str, Any]] = {
    "ref": {"ref": _STR},
    "join": {
        "join": _STR,
        "items": _ITEMS,
        "nest": _INT,
        "first_soft": _BOOL,
        "prefix": _STR,
        "suffix": _STR,
        "no_soft": _BOOL,
    },
    "group": {"group": _LIST},
    "line": {"line": _LIST, "nest": _INT},
    "opt": {"opt": _EXPR},
    "align": {"align": _INT, "doc": _EXPR},
    "fill": {"fill": _LIST},
    "soft": {"soft": _TRUTHY, "indent": _INT},
    "break": {"break": _TRUTHY, "indent": _INT},
    "hard_break": {"hard_break": _TRUTHY, "indent": _INT},
    "line_suffix": {"line_suffix": _STR},
    "suffix_when": {"suffix_when": _DICT, "attr": _STR, "text": _STR},
    "when": {"when": _DICT, "then": _EXPR, "else": _EXPR},
    "indent": {},
    "intent": {},
    # 「确保一个空格」（行内装配期求值，见 primitives/line.py）：用于转义标识符
    # 这类尾部已带终结空格的 token 之后，避免布局再补一个空格成双。
    "space": {"space": _TRUTHY},
}

_INTENTS = ("compact", "wrap", "align", "anchor")
_BREAK_KEYS = ("soft", "break", "hard_break")


def validate_layouts(layouts: dict[str, dict]) -> None:
    """校验全部布局段（加载期一次；非法 → ConfigError 点名节点/字段）。"""
    for node_type, layout in layouts.items():
        _validate_section(node_type, layout)


def _validate_section(node_type: str, layout: dict) -> None:
    prefix = f"{node_type}.renderer"
    for field in ("layout", "head"):
        if field in layout:
            _validate_expr(layout[field], f"{prefix}.{field}")
    if "tail" in layout:
        _validate_tail(layout["tail"], f"{prefix}.tail")
    body = layout.get("body")
    if isinstance(body, dict):
        for field in ("layout", "head", "tail"):
            if field in body:
                _validate_expr(body[field], f"{prefix}.body.{field}")


def _validate_tail(tail: Any, where: str) -> None:
    """tail 段特例：字符串=字面量；`{text, break}`=文本收尾配置；其余=表达式。"""
    if isinstance(tail, dict) and "text" in tail:
        _check_type(tail["text"], _STR, f"{where}.text")
        if "break" in tail:
            _check_type(tail["break"], _INT, f"{where}.break")
        return
    _validate_expr(tail, where)


def _validate_expr(expr: Any, where: str) -> None:
    """递归校验一个布局表达式（字符串=文本；表=原语；其它交给求值器兜底）。"""
    if not isinstance(expr, dict):
        return
    primitive = _primitive_of(expr)
    if primitive is None:
        raise ConfigError(f"布局表达式不含已知原语：{where} 键={sorted(expr)}")
    _VALIDATORS[primitive](expr, where)


# ── 各原语的校验器（每个都保持低复杂度，避免结构欠账） ──


def _v_fields(primitive: str) -> Callable[[dict, str], None]:
    """按 _SPECS 校验字段类型的通用校验器（ref/join/line_suffix 等）。"""

    def _validate(expr: dict, where: str) -> None:
        _check_fields(expr, _SPECS[primitive], f"{where}.{primitive}")

    return _validate


def _v_sequence(
    primitive: str, field: str, item_validator: Callable[[Any, str], None]
) -> Callable[[dict, str], None]:
    """序列原语校验器工厂（group/fill/line 共用，避免三份重复实现）。"""
    fields_validator = _v_fields(primitive)

    def _validate(expr: dict, where: str) -> None:
        fields_validator(expr, where)
        for i, item in enumerate(expr.get(field) or []):
            item_validator(item, f"{where}.{field}[{i}]")

    return _validate


_v_group = _v_sequence("group", "group", _validate_expr)
_v_fill = _v_sequence("fill", "fill", _validate_expr)


def _v_opt(expr: dict, where: str) -> None:
    _v_fields("opt")(expr, where)
    _validate_expr(expr.get("opt"), f"{where}.opt")


def _v_align(expr: dict, where: str) -> None:
    _v_fields("align")(expr, where)
    _validate_expr(expr.get("doc"), f"{where}.doc")


def _v_when(expr: dict, where: str) -> None:
    _v_fields("when")(expr, where)
    for branch in ("then", "else"):
        if branch in expr:
            _validate_expr(expr[branch], f"{where}.{branch}")


def _v_break(expr: dict, where: str) -> None:
    _check_fields(expr, _SPECS[_primitive_of(expr) or ""], where)


def _v_noop(expr: dict, where: str) -> None:
    del expr, where


def _v_intent(expr: dict, where: str) -> None:
    kind = expr.get("intent")
    if not isinstance(kind, str):
        raise ConfigError(
            f"{where}.intent：类型不符（期望 str，实得 {type(kind).__name__}={kind!r}）"
        )
    if kind not in _INTENTS:
        raise ConfigError(f"{where}.intent：未知意图 {kind!r}（已知 {', '.join(_INTENTS)}）")
    _v_fields("intent")(expr, where)
    if kind == "compact":
        _check_fields(expr, {"sep": _STR, "first_soft": _BOOL}, f"{where}.intent")
    if kind == "align":
        _check_fields(expr, {"align": _INT}, f"{where}.intent")
        _validate_expr(expr.get("doc"), f"{where}.doc")
    if kind == "anchor":
        _check_fields(expr, {"text": _STR}, f"{where}.intent")
    _check_intent_items(kind, expr, where)


def _check_intent_items(kind: str, expr: dict, where: str) -> None:
    """intent 的 items/nest 参数（compact/wrap 共用；align/anchor 不消费）。"""
    if kind not in ("compact", "wrap"):
        return
    _check_fields(expr, {"items": _ITEMS, "nest": _INT}, f"{where}.intent")


def _validate_line_item(item: Any, where: str) -> None:
    """line 元素：三态换行字典（soft/break/hard_break + indent）或嵌套表达式。"""
    if not isinstance(item, dict):
        return
    if not any(key in item for key in _BREAK_KEYS):
        _validate_expr(item, where)
        return
    _check_fields(item, {"indent": _INT}, where)
    for key in _BREAK_KEYS:
        if key in item:
            _check_type(item[key], _TRUTHY, f"{where}.{key}")


_v_line = _v_sequence("line", "line", _validate_line_item)


def _primitive_of(expr: dict) -> str | None:
    """表达式里的原语键（多个原语键并存 → 报错，避免求值顺序歧义）。"""
    keys = [key for key in expr if key in _SPECS]
    if len(keys) > 1:
        raise ConfigError(f"布局表达式含多个原语键：{sorted(keys)}（{expr}）")
    return keys[0] if keys else None


def _check_fields(expr: dict, spec: dict[str, Any], where: str) -> None:
    for key, kind in spec.items():
        if key in expr:
            _check_type(expr[key], kind, f"{where}.{key}")


def _check_type(value: Any, kind: Any, where: str) -> None:
    if kind is _EXPR:
        return
    if isinstance(kind, tuple):
        ok = isinstance(value, kind)
    else:
        ok = isinstance(value, kind)
        if kind is _INT and isinstance(value, bool):
            ok = False
    if not ok:
        raise ConfigError(
            f"{where}：类型不符（期望 {_type_name(kind)}，实得 {type(value).__name__}={value!r}）"
        )


def _type_name(kind: Any) -> str:
    if kind is _EXPR:
        return "expr"
    if isinstance(kind, tuple):
        return "/".join(item.__name__ for item in kind)
    return kind.__name__


_VALIDATORS: dict[str, Callable[[dict, str], None]] = {
    "ref": _v_fields("ref"),
    "join": _v_fields("join"),
    "group": _v_group,
    "line": _v_line,
    "opt": _v_opt,
    "align": _v_align,
    "fill": _v_fill,
    "soft": _v_break,
    "break": _v_break,
    "hard_break": _v_break,
    "line_suffix": _v_fields("line_suffix"),
    "suffix_when": _v_fields("suffix_when"),
    "when": _v_when,
    "indent": _v_noop,
    "intent": _v_intent,
    "space": _v_fields("space"),
}
