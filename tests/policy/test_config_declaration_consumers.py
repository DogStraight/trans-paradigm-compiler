"""声明-消费对称门禁：不许把**被展平的父表**当配置键读。

背景（2026-12-08，T4-D2 连续两例）：`ConfigRegistry` 把内联嵌套表展平成点键
（`[formatter.style]` → `formatter.style.indent_width`），但消费方仍按父表键
`ConfigRegistry.get("formatter.style")` 读取 ⇒ `KeyError` 被当成"未声明"、静默取
代码默认值。声明值与默认值恰好相同时**整段配置是死的**（`formatter.style` /
`formatter.wrap` 各一例）。

本门禁的判据（零误报形态）：对每个内置语言包，
**若某个被代码读取的字面量键 K 未声明，但存在 `K.*` 子键 ⇒ 该读取必然失败**，
即父表读取 bug；反之 K 精确声明（文件式表键，如 `renderer.style`）合法。

边界：只扫**字面量**键（`ConfigRegistry.get("...")` / `declare_cfg("...")`）；
f-string/变量拼接的键不在静态面（已知折扣，动态键由运行时路径覆盖）。
扫描面 = 引擎目录 + `grammar/*/plugins/**/*.py`（不含 tests/tools）。

Doc: docs/gaps/gap-cross-pack-duplication.md（D2）
"""
from __future__ import annotations

import ast
import sys
from pathlib import Path

import pytest

_ROOT = Path(__file__).resolve().parents[2]
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from core import config_registry  # noqa: E402

_ENGINE = (
    "core",
    "lexer",
    "parser",
    "linter",
    "preprocessor",
    "analyzer",
    "transform",
    "renderer",
    "pipeline",
)


def _packs() -> list[Path]:
    return sorted(
        p for p in (_ROOT / "grammar").iterdir() if (p / "tpc.toml").is_file()
    )


def _code_files(pack: Path) -> list[Path]:
    """引擎代码 + **该包自己的**插件代码（别的包插件不会在本包下运行）。"""
    files: list[Path] = []
    for name in _ENGINE:
        files.extend(sorted((_ROOT / name).rglob("*.py")))
    files.append(_ROOT / "main.py")
    files.extend(sorted((pack / "plugins").rglob("*.py")))
    return [p for p in files if "__pycache__" not in p.parts]


def _declared_keys(pack: Path) -> set[str]:
    """语言包声明键（含插件清单）——与 ConfigRegistry 生成 `_entries` 同一来源。"""
    decls = config_registry._load_meta_declarations(  # noqa: SLF001 — 门禁直接查声明面
        grammar_dir=pack.relative_to(_ROOT).as_posix()
    )
    return {d[0] for d in decls}


def _config_literals(pack: Path) -> dict[str, tuple[str, int]]:
    """该包会执行的代码里 `ConfigRegistry.get("K")` / `declare_cfg("K")` 字面量键。"""
    out: dict[str, tuple[str, int]] = {}
    for path in _code_files(pack):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        rel = path.relative_to(_ROOT).as_posix()
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call) or not node.args:
                continue
            arg = node.args[0]
            if not isinstance(arg, ast.Constant) or not isinstance(arg.value, str):
                continue
            func = node.func
            is_get = (
                isinstance(func, ast.Attribute)
                and func.attr == "get"
                and isinstance(func.value, ast.Name)
                and func.value.id == "ConfigRegistry"
            )
            is_declare = isinstance(func, ast.Name) and func.id == "declare_cfg"
            if is_get or is_declare:
                out.setdefault(arg.value, (rel, node.lineno))
    return out


def _parent_table_reads(
    declared: set[str], refs: dict[str, tuple[str, int]]
) -> list[tuple[str, str, int, list[str]]]:
    """K 未声明但存在 `K.*` 子键 → 父表读取（必然 KeyError）。"""
    violations: list[tuple[str, str, int, list[str]]] = []
    for key, (path, line) in refs.items():
        if key in declared:
            continue
        children = sorted(k for k in declared if k.startswith(key + "."))
        if children:
            violations.append((key, path, line, children))
    return violations


def test_detector_flags_parent_table_read():
    """判据单元自证：父表读取必红；精确表键/精确叶子键必绿。"""
    declared = {"formatter.wrap.over_column_penalty", "renderer.style"}
    assert _parent_table_reads(
        declared, {"formatter.wrap": ("x.py", 1)}
    ) == [("formatter.wrap", "x.py", 1, ["formatter.wrap.over_column_penalty"])]
    assert _parent_table_reads(
        declared, {"formatter.wrap.over_column_penalty": ("x.py", 2)}
    ) == []
    assert _parent_table_reads(declared, {"renderer.style": ("x.py", 3)}) == []
    assert _parent_table_reads(declared, {"not.declared": ("x.py", 4)}) == []


@pytest.mark.parametrize("pack", _packs(), ids=lambda p: p.name)
def test_code_never_reads_flattened_parent(pack: Path):
    """内置包：代码读取的键不得是"被展平父表"（改了会静默取默认值）。"""
    declared = _declared_keys(pack)
    violations = _parent_table_reads(declared, _config_literals(pack))
    assert not violations, (
        f"grammar/{pack.name} 的配置被按展平父表读取（必然 KeyError → 静默取默认值）：\n"
        + "\n".join(
            f"  {path}:{line}  ConfigRegistry.get({key!r}) —— 实际键：{children[:3]}…"
            for key, path, line, children in violations
        )
        + "\n请改为读点键（见 formatter/style.py 与 formatter/wrap.py 的修法）。"
    )
