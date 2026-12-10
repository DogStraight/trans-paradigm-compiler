"""tests/languages/c/test_c_symbol_name_paths.py — C 符号"取名路径"两处一致（T4-D7）。

背景：同一声明在 [Rule.parser].register（解析期符号，供 typedef/cast 判定）与
[Rule.analyzer.c_symbol_collect]（语义期 c_symbols 产物）各写一份"取名路径"。
两边表达能力相同（都接受路径列表），但 C 曾漏抄：Declaration 3 条 vs 1 条、
ParamDecl 4 条 vs 2 条 ⇒ 函数指针声明符的名字只进 parser、不进 c_symbols
（见 docs/gaps/gap-cross-pack-duplication.md D7 复现表）。

判据：
  1. 静态一致门禁：凡同一条规则同时声明两处，路径集合必须相等（parser 侧去掉
     item_path[*]. 前缀后比较）；改前 Declaration/ParamDecl 红。
  2. 产物回归：4 个嵌套声明符形态的名字必须出现在 c_symbols（改前全缺）。
"""

import tomllib
from pathlib import Path

import pytest

from analyzer.traversal import AnalysisTraversal
from grammar.c.plugins.semantics import _api

_RULES = "grammar/c"
_REPO = Path(__file__).resolve().parents[3]
_PACK = _REPO / _RULES
# 必须被覆盖的三处双声明站点（漏抄过的两处 + 一直一致的一处，防规则改名后门禁静默变空）
_EXPECTED_SITES = {"Declaration", "ParamDecl", "FuncDef"}


def _as_list(value: object) -> list[str]:
    if isinstance(value, str):
        return [value] if value else []
    if isinstance(value, list):
        return [str(v) for v in value if isinstance(v, str) and v]
    return []


def _strip_item_prefix(path: str, item_path: str | None) -> str:
    """parser 路径的条目容器前缀（如 declarators.items[*].）→ 相对路径。"""
    if not item_path:
        return path
    for prefix in (f"{item_path}[*].", f"{item_path}."):
        if path.startswith(prefix):
            return path[len(prefix):]
    return path


def _declared_sites() -> dict[str, dict]:
    """扫描 C 包 TOML：同时声明 register 与 c_symbol_collect 的规则。"""
    sites: dict[str, dict] = {}
    for toml_path in sorted(_PACK.rglob("*.toml")):
        data = tomllib.loads(toml_path.read_text(encoding="utf-8"))
        for rule, body in data.items():
            if not isinstance(body, dict):
                continue
            parser_cfg = body.get("parser") or {}
            analyzer_cfg = (body.get("analyzer") or {}).get("c_symbol_collect")
            if not isinstance(parser_cfg, dict) or not isinstance(analyzer_cfg, dict):
                continue
            if "register" not in parser_cfg:
                continue
            sites[rule] = {
                "file": toml_path.relative_to(_REPO).as_posix(),
                "register": parser_cfg["register"],
                "collect": analyzer_cfg,
            }
    return sites


def _parser_path_set(entries: object, item_path: str | None) -> set[str]:
    """register 条目（单条或列表）→ 路径集合（去条目容器前缀）。"""
    if isinstance(entries, dict):
        entries = [entries]
    if not isinstance(entries, list):
        return set()
    paths: set[str] = set()
    for entry in entries:
        if not isinstance(entry, dict):
            continue
        for raw in _as_list(entry.get("name_paths")) + _as_list(
            entry.get("name_path")
        ):
            paths.add(_strip_item_prefix(raw, item_path))
    return paths


def test_parser_and_analyzer_declare_same_name_paths():
    """同规则两处的取名路径集合必须相等（改前 Declaration 3 vs 1、ParamDecl 4 vs 2 红）。"""
    sites = _declared_sites()
    assert _EXPECTED_SITES <= set(sites), (
        f"双声明站点缺失：期望 {_EXPECTED_SITES}，实际 {set(sites)}（规则改名？）"
    )

    mismatches: list[str] = []
    for rule, site in sorted(sites.items()):
        collect = site["collect"]
        parser_paths = _parser_path_set(site["register"], collect.get("item_path"))
        analyzer_paths = set(_as_list(collect.get("name_path")))
        if parser_paths != analyzer_paths:
            mismatches.append(
                f"{rule}（{site['file']}）：parser={sorted(parser_paths)} "
                f"analyzer={sorted(analyzer_paths)}"
            )
    assert not mismatches, (
        "同一条规则的 parser.register 与 analyzer.c_symbol_collect 取名路径不一致"
        "（漏抄会让符号只进解析期、不进 c_symbols）：\n" + "\n".join(mismatches)
    )


def _records(c, src: str) -> list[dict]:
    ast = c["parser"].parse(c["lexer"].tokenize(src))
    assert ast is not None, f"解析失败：{src!r}"
    at = AnalysisTraversal(c["rules"], rules_dir=_RULES)
    at.analyze(ast)
    return _api.product_from(at)["records"]


@pytest.mark.parametrize(
    ("src", "name", "kind"),
    [
        ("typedef int (*fp)(int);\n", "fp", "typedef"),
        ("int (*handler)(int);\n", "handler", "function"),
        ("int (*(*f)(int))(char);\n", "f", "function"),
        ("void g(int (*cb)(int)) { }\n", "cb", "variable"),
    ],
)
def test_nested_declarator_name_reaches_product(c, src, name, kind):
    """函数指针声明符的声明名必须进 c_symbols（改前 4 个形态全缺）。"""
    records = _records(c, src)
    got = [(r["name"], r["kind"]) for r in records]
    hit = [r for r in records if r["name"] == name]
    assert hit, f"{name} 未进 c_symbols：{got}"
    assert hit[0]["kind"] == kind, f"{name} kind 错：{got}"
