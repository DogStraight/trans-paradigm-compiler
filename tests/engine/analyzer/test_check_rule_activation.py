"""postpass 规则的激活/元数据面契约（0.1.5 块 10 / T4-D1）。

被测：`grammar/verilog/plugins/checks/` 的 L2 postpass 规则（CC001/LC001/
UN001/W101-W106/W201/W202/WC001/AW001-002/EX001）必须与 L1 声明式规则
共用**同一激活集与元数据来源**（`[[checks]]` 记录），不得直发硬编码
code/level/message。

改前红（本轮判据）：
  1. `enabled=[]` ⇒ postpass 规则也静默（改前 CC001/LC001/UN001 照报）；
  2. 用户配置 `checks.enabled` 可引用 postpass 规则 id（改前 fail-fast
     "引用不存在的规则 id"）；
  3. `checks.overrides` 的 severity 对 postpass 规则生效（改前恒 warning）；
  4. message 来自规则记录（改前 AW001 与 `always.toml` 漂移）。

回归守卫（改前已绿，改后被锁住的不变式）：
  - 默认配置下 postpass 规则照常报告（防判据 1 因"本来就全灭"而假绿）；
  - W201 的 message 变体按报告点选取（赋值 / 端口连接各取各的模板）。

Doc: docs/gaps/gap-cross-pack-duplication.md（D1）/ analyzer/semantic_checks.md（§3/§5）
"""

from __future__ import annotations

import json
import os

import pytest

from analyzer.checker import ProjectChecker

_RULES = "grammar/verilog"

#: case 无 default（CC001）+ 组合逻辑保持路径（LC001）+ 未使用声明（UN001）
_CASE_SRC = """module t(input [1:0] s, output reg y);
  reg unused_sig;
  always @* begin
    if (s == 2'd0) y = 1'b0;
    else case (s) 2'd1: y = 1'b1; endcase
  end
endmodule
"""

#: 同一断言的两种报告点：赋值截断（W201 默认模板）+ 端口连接截断（port 变体）
_WIDTH_SRC = """module child(input [3:0] a);
endmodule
module top(input [7:0] x, output [3:0] y);
  child u_a(.a(x));
  assign y = x;
endmodule
"""

#: 时序 always 内阻塞赋值（AW001；message 曾与 always.toml 漂移）
_AW_SRC = """module t(input clk, input d, output reg q);
  always @(posedge clk) q = d;
endmodule
"""


def _write(tmp_path, src: str) -> str:
    path = tmp_path / "case.sv"
    path.write_text(src, encoding="utf-8")
    return str(path)


def _check(tmp_path, src: str, *, enabled=None) -> dict:
    """写入源码 → ProjectChecker.check → report。"""
    return ProjectChecker(rules_dir=_RULES, enabled_rules=enabled).check(
        _write(tmp_path, src)
    )


def _diags(report: dict) -> list[dict]:
    """report 内全部语义诊断（展平）。"""
    return [d for f in report.get("files", []) for d in f.get("semantic", [])]


def _codes(report: dict) -> set[str]:
    return {str(d.get("code")) for d in _diags(report) if d.get("code")}


@pytest.fixture
def user_config(tmp_path, monkeypatch):
    """把 `$TPC_CONFIG` 指向临时用户配置（find_user_config 的第一优先级）。"""

    def _install(checks: dict) -> str:
        path = tmp_path / "tpc_config.json"
        path.write_text(json.dumps({"checks": checks}), encoding="utf-8")
        monkeypatch.setenv("TPC_CONFIG", str(path))
        return str(path)

    return _install


# ── 判据 1：激活集是唯一开关 ────────────────────────────────────────────


def test_empty_enabled_silences_postpass_rules(tmp_path):
    """enabled=[] ⇒ postpass 规则静默（改前：CC001/LC001/UN001 照报）。"""
    report = _check(tmp_path, _CASE_SRC, enabled=[])
    assert not (_codes(report) & {"CC001", "LC001", "UN001"}), (
        f"enabled=[] 下 postpass 规则仍报告：{sorted(_codes(report))}"
    )


def test_default_config_reports_postpass_rules(tmp_path):
    """默认配置（enabled=None）下三条规则仍报告——判据 1 的非空对照。"""
    codes = _codes(_check(tmp_path, _CASE_SRC))
    assert {"CC001", "LC001", "UN001"} <= codes, codes


# ── 判据 2：用户配置可引用 postpass 规则 id ─────────────────────────────


def test_user_config_can_enable_postpass_rule(tmp_path, user_config):
    """`checks.enabled=["CC001"]` 不再 fail-fast，且只留 CC001。"""
    user_config({"enabled": ["CC001"]})
    codes = _codes(_check(tmp_path, _CASE_SRC))
    assert codes == {"CC001"}, codes


def test_user_config_enabled_keeps_other_postpass_rules_off(tmp_path, user_config):
    """只启用 LC001 时 CC001/UN001 静默（"不选即关"对 postpass 同样成立）。"""
    user_config({"enabled": ["LC001"]})
    codes = _codes(_check(tmp_path, _CASE_SRC))
    assert codes == {"LC001"}, codes


# ── 判据 3：severity override 生效 ──────────────────────────────────────


def test_severity_override_applies_to_postpass_rule(tmp_path, user_config):
    """`overrides.CC001.severity="error"` ⇒ 诊断 level 由记录给出。"""
    user_config({"enabled": ["CC001"], "overrides": {"CC001": {"severity": "error"}}})
    diags = [d for d in _diags(_check(tmp_path, _CASE_SRC)) if d.get("code") == "CC001"]
    assert diags, "CC001 未报告（判据前提不成立）"
    assert {d.get("level") for d in diags} == {"error"}, diags


# ── 判据 4：message 来自规则记录 ────────────────────────────────────────


def test_message_from_rule_record_not_hardcoded(tmp_path):
    """AW001 message 取 `always.toml`（含 svlint 条款名），改前代码文本无此串。"""
    report = _check(tmp_path, _AW_SRC, enabled=["AW001"])
    msgs = [str(d.get("message", "")) for d in _diags(report) if d.get("code") == "AW001"]
    assert msgs, "AW001 未报告（判据前提不成立）"
    assert all("svlint blocking_assignment_in_always_ff" in m for m in msgs), msgs
    assert all("q = …" in m for m in msgs), msgs  # {target} 插值


# ── 回归守卫：message 变体按报告点选取 ──────────────────────────────────


def test_w201_message_variants_by_site(tmp_path):
    """W201 两个报告点各取 `[checks.messages]` 对应变体（赋值 / 端口连接）。"""
    report = _check(tmp_path, _WIDTH_SRC, enabled=["W201"])
    msgs = [str(d.get("message", "")) for d in _diags(report) if d.get("code") == "W201"]
    assert any(m.startswith("赋值宽度截断：") for m in msgs), msgs
    assert any(m.startswith("端口连接宽度截断：") for m in msgs), msgs


# ── 引擎原语：记录读取 / 报告出口 ───────────────────────────────────────


class _StubAnalyzer:
    """只提供 `active_rule_ids`/`_plugins_dir_of` 所需的两个属性。"""

    def __init__(self, rules_dir: str, enabled: list[str] | None) -> None:
        self._rules_dir = rules_dir
        self._checks_enabled = enabled


class _StubContext:
    """只提供 `extra` 与 `report`（记录诊断）。"""

    def __init__(self) -> None:
        self.extra: dict = {}
        self.diagnostics: list = []

    def report(self, message, code="", level="error", node=None, related=None) -> None:
        self.diagnostics.append(
            {"message": message, "code": code, "level": level, "node": node,
             "related": related}
        )


def test_active_rule_records_reflects_activation_and_override(monkeypatch):
    """`active_rule_records` 返回生效记录：激活过滤 + severity 覆盖。"""
    from analyzer import checks

    monkeypatch.setattr(
        checks,
        "load_user_check_config",
        lambda plugins_dir="": {"overrides": {"CC001": {"severity": "error"}}},
    )
    records = checks.active_rule_records(_StubAnalyzer(_RULES, ["CC001"]))
    assert set(records) == {"CC001"}
    assert records["CC001"]["severity"] == "error"


def test_report_rule_formats_and_reports(monkeypatch):
    """`report_rule` 按记录插值 message + 取 severity。"""
    from analyzer import checks

    monkeypatch.setattr(
        checks,
        "load_user_check_config",
        lambda plugins_dir="": {
            "overrides": {"LC001": {"severity": "error"}},
            "per_file": {},
        },
    )
    analyzer = _StubAnalyzer(_RULES, ["LC001"])
    ctx = _StubContext()
    checks.report_rule(analyzer, ctx, "LC001", signal="y")
    assert len(ctx.diagnostics) == 1
    diag = ctx.diagnostics[0]
    assert diag["code"] == "LC001"
    assert diag["level"] == "error"
    assert "y" in diag["message"]


def test_report_rule_undeclared_id_fails_fast():
    """报告出口对未声明规则 id 直接报错（拼写错误不得静默不报）。"""
    from analyzer import checks
    from core.errors import ConfigError

    analyzer = _StubAnalyzer(_RULES, [])
    with pytest.raises(ConfigError) as exc:
        checks.report_rule(analyzer, _StubContext(), "ZZ999")
    assert "ZZ999" in str(exc.value)


def test_report_rule_inactive_is_silent():
    """已声明但未激活 → 静默（不是错误）。"""
    from analyzer import checks

    ctx = _StubContext()
    checks.report_rule(_StubAnalyzer(_RULES, []), ctx, "CC001")
    assert ctx.diagnostics == []


def test_report_rule_missing_variant_fails_fast():
    """message 变体缺失 → fail-fast（规则数据与报告点不一致不得静默）。"""
    from analyzer import checks
    from core.errors import ConfigError

    analyzer = _StubAnalyzer(_RULES, ["W201"])
    with pytest.raises(ConfigError) as exc:
        checks.report_rule(analyzer, _StubContext(), "W201", variant="nope")
    assert "nope" in str(exc.value)


def test_postpass_rules_are_configurable_ids():
    """全部 postpass 规则 id 都在规则表里（用户配置引用校验的前提）。"""
    from core.check_registry import get_check_rules

    declared = {r.get("id") for r in get_check_rules(os.path.join(_RULES, "plugins"))}
    expected = {
        "CC001", "LC001", "UN001", "W101", "W102", "W103", "W104", "W105",
        "W106", "WC001", "W201", "W202", "AW001", "AW002", "EX001",
    }
    assert expected <= declared, sorted(expected - declared)
