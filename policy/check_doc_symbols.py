"""check_doc_symbols.py — 导航索引的**符号级**锚点门禁（docs/MODEL_INDEX.md）。

背景（2026-12-08）：MODEL_INDEX 是"知识单元 → 文档 → 实现 → 验证"的跳转表，实现列
写 `path.py::symbol`。既有 `check_doc_refs.py` 只验到**文件级**（D3 明确不查 :: 后
符号）——函数/类改名或搬家后，表仍"看起来对"，下个 session 按表找实现会得到错答案
（实测：把 `analyzer/...::_resolve_cached` 改成不存在的名字，check_doc_refs 仍 PASS）。

本门禁用 **AST** 验符号存在（不 import 被检查代码，纯标准库）：
  - 单个：`path.py::fn`
  - 类成员：`path.py::Class.method`
  - 并列：`path.py::A.b/C.d`（斜杠）或 `path.py::{fn_a,fn_b}`（花括号）
只处理反引号代码段里含 `::` 的引用；没有 `::` 的路径/目录引用跳过。
文件不存在也报（路径相对仓库根解析）。

边界（与相邻门禁分工）：
  - `check_doc_refs.py`：文档/代码 `Doc:` 的**文件级**引用与导航条目；
  - `check_invariants.py`：`docs/invariants.toml` 的 gate/violation_probe 锚点；
  - 本脚本：`MODEL_INDEX.md` 的 `path::symbol` 锚点（唯一来源 = 该表）。

用法：
  python policy/check_doc_symbols.py             # 门禁
  python policy/check_doc_symbols.py --root DIR  # 测试/诊断
退出码：0 = 全解析；1 = 存在失效锚点或 MODEL_INDEX 缺失（fail-closed）。

Doc: policy/doc-alignment.md
"""
from __future__ import annotations

import argparse
import ast
import re
import sys
from dataclasses import dataclass
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))
from core.console import ensure_utf8_stdio  # noqa: E402

ensure_utf8_stdio()

_INDEX_REL = "docs/MODEL_INDEX.md"


@dataclass(frozen=True)
class Finding:
    line: int
    ref: str
    reason: str


def _module_names(tree: ast.Module) -> set[str]:
    """模块顶层可引用名：def/class/赋值/导入别名。"""
    names: set[str] = set()
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            names.add(node.name)
        elif isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name):
                    names.add(target.id)
        elif isinstance(node, ast.AnnAssign) and isinstance(node.target, ast.Name):
            names.add(node.target.id)
        elif isinstance(node, ast.ImportFrom):
            for alias in node.names:
                names.add(alias.asname or alias.name)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                names.add(alias.asname or alias.name.split(".")[0])
    return names


def _self_attrs(node: ast.AST) -> set[str]:
    """类内 `self.x = ...` / `self.x: T = ...` 的属性名（实例属性也是可引用符号）。"""
    out: set[str] = set()
    for sub in ast.walk(node):
        targets: list[ast.expr] = []
        if isinstance(sub, ast.Assign):
            targets = list(sub.targets)
        elif isinstance(sub, ast.AnnAssign):
            targets = [sub.target]
        for target in targets:
            if (
                isinstance(target, ast.Attribute)
                and isinstance(target.value, ast.Name)
                and target.value.id == "self"
            ):
                out.add(target.attr)
    return out


def _class_members(tree: ast.Module, class_name: str) -> set[str] | None:
    """类体内可引用成员（方法/类级赋值/`self.x` 实例属性）；类不存在 → None。"""
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and node.name == class_name:
            members: set[str] = set()
            for item in node.body:
                if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    members.add(item.name)
                elif isinstance(item, ast.Assign):
                    for target in item.targets:
                        if isinstance(target, ast.Name):
                            members.add(target.id)
                elif isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
                    members.add(item.target.id)
            members |= _self_attrs(node)
            return members
    return None


def _split_symbols(raw: str) -> list[str]:
    """`{a,b}` / `A.b/C.d` → 逐个符号；`Class.method` 保持一段。"""
    s = raw.strip()
    if s.startswith("{") and s.endswith("}"):
        s = s[1:-1]
    return [p.strip() for p in re.split(r"[/,]", s) if p.strip()]


def _check_ref(
    root: Path, ref: str, parsed: dict[str, ast.Module | None]
) -> str | None:
    """单个 `path::symbol` 引用 → 失败原因；None = 通过。"""
    path_part, _, sym_part = ref.partition("::")
    if not path_part.strip() or not sym_part.strip():
        return None  # 反引号里只有分隔符/空符号：不是锚点（如正文提 "::"）
    target = root / path_part
    if not target.is_file():
        return f"目标文件不存在：{path_part}"
    if path_part not in parsed:
        try:
            parsed[path_part] = ast.parse(target.read_text(encoding="utf-8"))
        except (OSError, SyntaxError) as exc:
            return f"无法解析目标文件：{exc}"
    tree = parsed[path_part]
    assert tree is not None
    top = _module_names(tree)
    for sym in _split_symbols(sym_part):
        sym = sym.removesuffix("()")
        if "." in sym:
            cls, member = sym.split(".", 1)
            members = _class_members(tree, cls)
            if members is None:
                return f"类不存在：{path_part}::{cls}"
            if member not in members:
                return f"类成员不存在：{path_part}::{sym}"
        elif sym not in top:
            return f"符号不存在：{path_part}::{sym}"
    return None


def _iter_code_spans(line: str):
    """按 Markdown 代码段规则产出反引号内容（**支持 RST 双反引号** `` `NAME ``）。

    不能用 `line.split("`")[1::2]`：行内出现 `` `NAME `` 或不同长度的反引号 run 时，
    奇偶会错位、后续真实锚点整段漏检（`MODEL_INDEX` 的宏展开行就是这种形态）。
    """
    i, n = 0, len(line)
    while i < n:
        if line[i] != "`":
            i += 1
            continue
        ticks = 1
        while i + ticks < n and line[i + ticks] == "`":
            ticks += 1
        start = i + ticks
        j = start
        while j < n:
            if line[j] == "`":
                close = 1
                while j + close < n and line[j + close] == "`":
                    close += 1
                if close == ticks:
                    yield line[start:j]
                    i = j + close
                    break
                j += close
            else:
                j += 1
        else:
            break  # 未闭合：本行剩余内容不是代码段


def _iter_refs(text: str):
    """逐行产出代码段里的 `::` 引用（带行号）。"""
    for line_no, line in enumerate(text.splitlines(), 1):
        for span in _iter_code_spans(line):
            if "::" in span:
                yield line_no, span.strip()


def collect(root: Path) -> list[Finding]:
    index = root / _INDEX_REL
    if not index.is_file():
        return [Finding(1, _INDEX_REL, "导航索引缺失（fail-closed）")]
    parsed: dict[str, ast.Module | None] = {}
    findings: list[Finding] = []
    seen: set[tuple[int, str]] = set()
    for line_no, ref in _iter_refs(index.read_text(encoding="utf-8")):
        if (line_no, ref) in seen:
            continue
        seen.add((line_no, ref))
        reason = _check_ref(root, ref, parsed)
        if reason is not None:
            findings.append(Finding(line_no, ref, reason))
    return findings


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="MODEL_INDEX 符号级锚点门禁")
    parser.add_argument("--root", default=None, help="扫描根目录（默认仓库根）")
    args = parser.parse_args(argv)
    root = Path(args.root) if args.root else _REPO_ROOT
    findings = collect(root)
    if not findings:
        print("[PASS] MODEL_INDEX 符号锚点全部可解析")
        return 0
    print(f"[FAIL] 失效符号锚点 {len(findings)} 处：")
    for f in findings:
        print(f"  {_INDEX_REL}:{f.line}  {f.ref}  —— {f.reason}")
    return 1


if __name__ == "__main__":
    sys.exit(main())
