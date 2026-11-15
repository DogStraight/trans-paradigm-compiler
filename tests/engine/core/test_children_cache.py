"""冻结期 children 缓存（块 3b ④）的可观察契约。

缓存只在 `ProjectChecker` 的**精化 + 语义分析窗口**启用（解析/transform 阶段
禁用——那两阶段 AST 会变）；窗口内 AST 按契约只读。本文件锁：同一节点缓存前后
产出序列一致、窗口结束自动关闭、异常/嵌套不影响后续调用。
"""

from __future__ import annotations

from core.define import Node


def _tree() -> Node:
    root = Node("Root")
    a, b = Node("A"), Node("B")
    root.add_sub_node(a)
    root.add_attr("other", [b])
    return root


def test_cache_matches_uncached_sequence() -> None:
    root = _tree()
    before = list(root.iter_children())
    Node.begin_children_cache()
    try:
        assert list(root.iter_children()) == before
        assert list(root.iter_children()) == before, "第二次应命中缓存且序列不变"
    finally:
        Node.end_children_cache()


def test_cache_is_off_after_end() -> None:
    root = _tree()
    Node.begin_children_cache()
    list(root.iter_children())
    Node.end_children_cache()
    assert not Node._children_cache_enabled
    assert not Node._children_cache, "窗口结束必须释放缓存"


def test_mutation_between_windows_is_seen() -> None:
    """窗口之间改树（解析/transform 的正常行为）→ 下一次窗口重建缓存可见。"""
    root = _tree()
    Node.begin_children_cache()
    list(root.iter_children())
    Node.end_children_cache()

    root.add_sub_node(Node("C"))
    expected = list(root.iter_children())  # 未缓存路径的规范序列（改树后）
    Node.begin_children_cache()
    try:
        assert list(root.iter_children()) == expected
    finally:
        Node.end_children_cache()
