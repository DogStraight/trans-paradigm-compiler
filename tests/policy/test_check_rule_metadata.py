"""检查规则元数据单一来源门禁（0.1.5 块 10 / T4-D1）。

问题（`docs/gaps/gap-cross-pack-duplication.md` D1）：同一"检查规则激活/
元数据"能力曾有两套载体——C 的 postpass 从 `[[checks]]` 记录取
message/severity，Verilog 的 postpass 直接硬编码 code/level/message。
用户配置引用这些码会被 fail-fast 判为 unknown，`enabled=[]` 也关不掉
它们（同一开关两套语义）。

本门禁把"规则元数据只能来自规则表"机器化（扫描 `grammar/verilog/plugins/
checks/`——该目录的诊断**全部**是规则诊断）：

  1. 插件代码不得出现 `context.report(...)`（诊断必须走
     `analyzer/checks.py::report_rule`，由记录给 code/level/message）；
  2. 插件代码不得出现 `code=` / `level=` 关键字实参（同一约束的另一种写法，
     防止绕过 report_rule 直接调其他报告面）；
  3. `report_rule(analyzer, context, "<ID>", ...)` 的规则 id 字面量必须在
     规则表声明、且 `kind = "__postpass__"`（哨兵：声明式符号分发永不命中，
     只由 postpass 触发）。

改前红：1/2 在 17 个报告点上成立；3 在迁移后成为拼写错误的硬门禁。

Doc: docs/gaps/gap-cross-pack-duplication.md（D1）/ analyzer/semantic_checks.md（§3/§5）
"""

from __future__ import annotations

import ast
import os
import sys

import pytest

_ROOT = os.path.dirname(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
)
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from tests import _rule_codes as rule_codes  # noqa: E402

_CHECKS_DIR = os.path.join(_ROOT, "grammar", "verilog", "plugins", "checks")
_RULES_DIR = "grammar/verilog"
_POSTPASS_KIND = "__postpass__"


def _plugin_files() -> list[str]:
    """checks/ 下全部插件 py（跳过 __pycache__）。"""
    out: list[str] = []
    for root, dirs, files in os.walk(_CHECKS_DIR):
        dirs[:] = [d for d in dirs if not d.startswith("__")]
        out.extend(os.path.join(root, f) for f in sorted(files) if f.endswith(".py"))
    return out


def _parsed() -> list[tuple[str, ast.Module]]:
    out = []
    for path in _plugin_files():
        with open(path, encoding="utf-8") as f:
            out.append((path, ast.parse(f.read(), filename=path)))
    return out


def _rel(path: str) -> str:
    return os.path.relpath(path, _ROOT).replace("\\", "/")


@pytest.fixture(scope="module")
def declared() -> dict[str, dict]:
    """规则表 id → 记录（加载语言包）。"""
    from analyzer.checker import ProjectChecker
    from core.check_registry import get_check_rules

    ProjectChecker(rules_dir=_RULES_DIR)  # 触发规则表加载
    return {
        str(r["id"]): r
        for r in get_check_rules(os.path.join(_RULES_DIR, "plugins"))
    }


def test_checks_plugins_do_not_report_directly():
    """诊断必须走 report_rule（记录给元数据）——插件内不得直调 context.report。"""
    bad: list[str] = []
    for path, tree in _parsed():
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            fn = node.func
            if isinstance(fn, ast.Attribute) and fn.attr == "report":
                bad.append(f"{_rel(path)}:{node.lineno}")
    assert not bad, (
        "检查插件直接调 context.report（绕过规则记录 ⇒ 用户配置关不掉、"
        "message/severity 不可配）：\n  " + "\n  ".join(bad)
    )


def test_checks_plugins_have_no_hardcoded_code_or_level():
    """插件内不得出现 code=/level= 关键字实参（元数据唯一来源 = [[checks]]）。"""
    bad: list[str] = []
    for path, tree in _parsed():
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                for kw in node.keywords:
                    if kw.arg in ("code", "level"):
                        bad.append(f"{_rel(path)}:{node.lineno} ({kw.arg}=)")
    assert not bad, (
        "检查插件硬编码 code/level（应由规则表提供）：\n  " + "\n  ".join(bad)
    )


def _report_rule_ids() -> list[tuple[str, str]]:
    """report_rule(analyzer, context, "<ID>") 的规则 id 字面量 + 位置。"""
    out: list[tuple[str, str]] = []
    for path, tree in _parsed():
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            fn = node.func
            name = fn.id if isinstance(fn, ast.Name) else (
                fn.attr if isinstance(fn, ast.Attribute) else ""
            )
            if name != "report_rule":
                continue
            if len(node.args) < 3:
                continue
            arg = node.args[2]
            if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                out.append((arg.value, f"{_rel(path)}:{node.lineno}"))
    return out


def test_report_rule_ids_are_declared_postpass_rules(declared):
    """report_rule 的 id 字面量必须已声明 + kind 哨兵（拼写错误当场红）。"""
    used = _report_rule_ids()
    assert used, "checks/ 下没有任何 report_rule 调用（本轮迁移未生效？）"
    unknown = [f"{rid} @ {where}" for rid, where in used if rid not in declared]
    assert not unknown, "report_rule 引用了未声明的规则 id：\n  " + "\n  ".join(unknown)
    wrong_kind = [
        f"{rid} @ {where}（kind={declared[rid].get('kind')!r}）"
        for rid, where in used
        if declared[rid].get("kind") != _POSTPASS_KIND
    ]
    assert not wrong_kind, (
        "postpass 规则的 kind 应为哨兵 "
        f"{_POSTPASS_KIND!r}（声明式符号分发永不命中）：\n  "
        + "\n  ".join(wrong_kind)
    )


def test_postpass_rules_carry_metadata(declared):
    """每条 postpass 规则必须有 message，变体表（若有）值非空字符串。"""
    postpass = {rid: r for rid, r in declared.items() if r.get("kind") == _POSTPASS_KIND}
    assert postpass, "规则表内没有 __postpass__ 规则（迁移未生效？）"
    for rid, rule in postpass.items():
        assert rule.get("message"), f"{rid} 缺 message"
        messages = rule.get("messages") or {}
        assert isinstance(messages, dict), f"{rid} 的 messages 应为表"
        for variant, tpl in messages.items():
            assert isinstance(variant, str) and variant, f"{rid} 变体名非法"
            assert isinstance(tpl, str) and tpl, f"{rid} 变体 {variant!r} 模板为空"


def test_rule_codes_are_not_duplicated_as_source_literals():
    """已声明规则不得再以 `code=` 字面量出现在插件源码（单一来源反证）。"""
    source = rule_codes.source_codes(_RULES_DIR)
    declared = rule_codes.declared_codes(_RULES_DIR)
    dup = sorted(source & declared)
    assert not dup, f"规则码同时出现在规则表与插件源码：{dup}"
