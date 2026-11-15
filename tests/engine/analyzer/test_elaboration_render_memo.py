"""signal_graph 插件的 per-run 渲染 memo（0.1.5 块 3a 判据）。

背景：tv80 check 时 `_GraphRunner` 对同一 AST 节点反复调用服务渲染（实测
41,288 次，占 elaborate 的显著开销）；AST 在同一次精化内不变，按节点身份缓存。
本文件只锁 memo 的**可观察行为**（同节点一次、不同节点分开、非节点空串），
真实收益由 `tests/perf --compare` 与诊断基线守。
"""

from __future__ import annotations

from core.define import Node

from analyzer.elaboration.driver import SolveCtx
from grammar.verilog.plugins.elaboration._graph import _GraphRunner


class _Svc:
    """最小渲染服务替身：记录调用、返回可辨认文本。"""

    def __init__(self) -> None:
        self.calls: list = []

    def render(self, node) -> str:
        self.calls.append(node)
        return f"<{node.node_name}>"


def _runner() -> tuple[_Svc, _GraphRunner]:
    svc = _Svc()
    return svc, _GraphRunner(SolveCtx(products={}, service=svc))  # pyright: ignore[reportArgumentType]


def test_same_node_renders_once() -> None:
    svc, runner = _runner()
    node = Node("Identifier")
    assert runner._render(node) == "<Identifier>"
    assert runner._render(node) == "<Identifier>"
    assert svc.calls == [node], "同一节点第二次应命中 memo，不再调服务"


def test_distinct_nodes_render_separately() -> None:
    svc, runner = _runner()
    a, b = Node("Identifier"), Node("Number")
    assert runner._render(a) == "<Identifier>"
    assert runner._render(b) == "<Number>"
    assert svc.calls == [a, b]


def test_non_node_renders_empty_without_service_call() -> None:
    svc, runner = _runner()
    assert runner._render(None) == ""
    assert runner._render("not-a-node") == ""
    assert svc.calls == []
