"""自测：导航索引符号锚点门禁（policy/check_doc_symbols.py）。

判据（可区分）：
  - 函数/类/方法/实例属性/导入别名/并列引用 ⇒ 通过；
  - 符号不存在 / 文件不存在 ⇒ findings；
  - MODEL_INDEX 缺失 ⇒ fail-closed（finding）。
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_MOD = ROOT / "policy" / "check_doc_symbols.py"


def _load():
    spec = importlib.util.spec_from_file_location("check_doc_symbols", _MOD)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


cs = _load()

_INDEX = "docs/MODEL_INDEX.md"
_MOD_SRC = '''\
from somewhere import exported as re_export


def fn_a():
    pass


def fn_b():
    pass


class Cls:
    attr = 1

    def method(self):
        self.instance_attr = 2


class A:
    b = 1


class C:
    d = 2
'''


def _tree(tmp_path: Path, index_body: str, mod_src: str = _MOD_SRC) -> Path:
    (tmp_path / "docs").mkdir(parents=True)
    (tmp_path / "pkg").mkdir()
    (tmp_path / _INDEX).write_text(index_body, encoding="utf-8")
    (tmp_path / "pkg" / "mod.py").write_text(mod_src, encoding="utf-8")
    return tmp_path


def test_symbols_resolve(tmp_path: Path):
    body = (
        "- `pkg/mod.py::fn_a`\n"
        "- `pkg/mod.py::Cls.method`\n"
        "- `pkg/mod.py::Cls.instance_attr`\n"
        "- `pkg/mod.py::Cls.attr`\n"
        "- `pkg/mod.py::A.b/C.d`\n"
        "- `pkg/mod.py::{fn_a,fn_b}`\n"
        "- `pkg/mod.py::re_export`\n"
        "- `pkg/mod.py`（无 :: 的路径引用不参与）\n"
    )
    assert cs.collect(_tree(tmp_path, body)) == []


def test_code_spans_survive_rst_double_backticks(tmp_path: Path):
    """RST 双反引号（`` `NAME ``）不得让同行的真实锚点漏检。"""
    body = "- `` `NAME `` 与 `pkg/mod.py::fn_a`\n"
    assert cs.collect(_tree(tmp_path / "ok", body)) == []
    body_bad = "- `` `NAME `` 与 `pkg/mod.py::nope`\n"
    assert len(cs.collect(_tree(tmp_path / "bad", body_bad))) == 1


def test_missing_symbol_reported(tmp_path: Path):
    body = "- `pkg/mod.py::nope`\n"
    findings = cs.collect(_tree(tmp_path, body))
    assert len(findings) == 1
    assert "符号不存在" in findings[0].reason


def test_missing_class_member_reported(tmp_path: Path):
    body = "- `pkg/mod.py::Cls.nope`\n"
    findings = cs.collect(_tree(tmp_path, body))
    assert len(findings) == 1
    assert "类成员不存在" in findings[0].reason


def test_missing_file_reported(tmp_path: Path):
    body = "- `pkg/nope.py::fn`\n"
    findings = cs.collect(_tree(tmp_path, body))
    assert len(findings) == 1
    assert "目标文件不存在" in findings[0].reason


def test_missing_index_fails_closed(tmp_path: Path):
    findings = cs.collect(tmp_path)
    assert len(findings) == 1
    assert "导航索引缺失" in findings[0].reason
