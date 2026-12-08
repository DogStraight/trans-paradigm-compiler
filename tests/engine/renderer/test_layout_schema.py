"""布局表达式 schema 校验（块 6：renderer layout schema）。

判据（改前红）：非法类型/取值在**加载期** fail-fast；合法布局照常通过。
"""

from __future__ import annotations

import pytest

from core.errors import ConfigError
from renderer.loader import load_layouts
from renderer.primitives.schema import validate_layouts
from renderer.renderer import Renderer


def _layouts(expr: dict) -> dict:
    return {"Foo": {"layout": expr}}


@pytest.mark.parametrize(
    ("expr", "where"),
    [
        ({"ref": 1}, "ref"),
        ({"group": "x"}, "group"),
        ({"line": "x"}, "line"),
        ({"join": []}, "join"),
        ({"align": "x", "doc": "a"}, "align"),
        ({"fill": "x"}, "fill"),
        ({"soft": "x"}, "soft"),
        ({"line_suffix": 1}, "line_suffix"),
        ({"intent": "bogus"}, "intent"),
        ({"intent": "compact", "nest": "x"}, "nest"),
        ({"suffix_when": "x"}, "suffix_when"),
        ({"space": "x"}, "space"),
        ({"when": "x"}, "when"),
        ({"line": [{"ref": 1}]}, r"line\[0\]"),
    ],
)
def test_invalid_layout_type_fails_fast(expr: dict, where: str) -> None:
    with pytest.raises(ConfigError, match=where):
        validate_layouts(_layouts(expr))


def test_invalid_tail_text_type_fails_fast() -> None:
    with pytest.raises(ConfigError, match=r"Foo\.renderer\.tail\.text"):
        validate_layouts({"Foo": {"tail": {"text": 1}}})


def test_unknown_primitive_fails_at_load() -> None:
    with pytest.raises(ConfigError, match="已知原语"):
        validate_layouts(_layouts({"not_a_primitive": 1}))


def test_valid_layout_passes() -> None:
    validate_layouts(
        {
            "Foo": {
                "layout": {
                    "line": [
                        "[",
                        {"ref": "inner"},
                        {"opt": {"join": ", ", "items": "items"}},
                        {"soft": True, "indent": 1},
                        {"intent": "compact", "items": "items", "sep": ", "},
                        {"align": 4, "doc": {"ref": "body"}},
                        {"when": {"attr": "kind", "eq": "x"}, "then": "x", "else": "y"},
                        {"suffix_when": {"startswith": "\\"}, "attr": "name", "text": " "},
                    ]
                },
                "head": {"group": [{"ref": "head"}, {"break": True}]},
                "tail": {"text": ";", "break": 1},
            }
        }
    )


def test_renderer_construction_rejects_bad_layout(tmp_path) -> None:
    """端到端接线：非法布局在 Renderer 构造期 fail-fast（不是渲染时才炸）。"""
    (tmp_path / "bad.toml").write_text(
        "[Foo.renderer]\nlayout = { ref = 1 }\n", encoding="utf-8"
    )
    with pytest.raises(ConfigError, match=r"Foo\.renderer\.layout\.ref"):
        Renderer(str(tmp_path))


@pytest.mark.parametrize(
    "rules_dir", ["grammar/verilog", "grammar/c", "grammar/c4", "grammar/yaml"]
)
def test_real_layouts_pass_schema(rules_dir: str) -> None:
    layouts: dict = {}
    load_layouts(rules_dir, layouts)
    assert layouts, f"{rules_dir} 未加载到布局"
    validate_layouts(layouts)
