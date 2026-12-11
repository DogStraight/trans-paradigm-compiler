"""Formatter plugin — 结构感知的 Verilog 格式化器

独立于主管线的轻量格式化服务。提供：
  1. 结构边界感知（module/begin/end/ifdef 嵌套追踪）
  2. 声明式品类对齐 + 命令式手写 pass
  3. ifdef/else/endif 宏结构保真

通过 tpc.toml [plugins] enabled 激活。
"""

from __future__ import annotations

import os
import re
from typing import Any

from .engine import FormatterEngine
from .passes.ifdef_annotate import run_ifdef_annotate
from .passes.wrap_comments import run_wrap_comments
from .syntax import TextStyle, default_text_style, load_text_style


# ── 默认品类配置 ──

DEFAULT_CATEGORIES: list[dict[str, Any]] = [
    {
        "name": "port_dir",
        "matcher": {"first_token": ["input", "output", "inout"]},
        "family": "port_dir",
        "align_port_names": True,
        "break_distance": 3,
    },
    {
        "name": "declaration",
        "matcher": {"first_token": ["reg", "wire"]},
        "family": "declaration",
        "break_distance": 3,
    },
    {
        "name": "parameter",
        "matcher": {"first_token": ["parameter", "localparam"]},
        "family": "parameter",
        "break_distance": 3,
    },
    {
        "name": "assignment",
        "matcher": {"first_token": ["assign"]},
        "family": "assignment",
        "break_distance": 3,
    },
    {
        "name": "genvar_integer",
        "matcher": {"first_token": ["genvar", "integer"]},
        "family": "declaration",
        "break_distance": 3,
    },
    {
        "name": "function",
        "matcher": {"first_token": ["function"]},
        "family": "function",
        "break_distance": 3,
    },
    {
        "name": "task",
        "matcher": {"first_token": ["task"]},
        "family": "function",
        "break_distance": 3,
    },
]


def _load_categories_from_config() -> list[dict] | None:
    """从 ConfigRegistry 读品类配置（语言包 tpc.toml 的 [[formatter.categories]]）。

    未加载 / 无配置时返回 None（调用方 fallback 到代码内默认值）。
    """
    from core.config_registry import ConfigRegistry
    try:
        cfg = ConfigRegistry.get("formatter.categories")
    except (KeyError, RuntimeError):
        # 只认两种"没有配置"：语言包未声明该键（KeyError）/ 配置未加载
        # （RuntimeError）——其它异常照抛，不静默降级。
        return None
    return cfg if isinstance(cfg, list) and cfg else None


def build_engine(
    categories: list[dict[str, Any]] | None = None,
    parser: Any = None,
    text_style: TextStyle | None = None,
) -> FormatterEngine:
    """从配置构建格式化引擎。

    parser：可选，语法感知 wrap 用——对超宽行现场解析拿 AST 断点
    （ConcatExpr 逗号/调用参数逗号/位选择内部可断不可断，全由 AST 结构
    推导，无硬编码）。未传入则 wrap 回退文本括号启发式。

    text_style：文本层事实（注释标点 + 指令前缀/名字，见 `syntax.py`）。未传 →
    本包声明（`default_text_style`）；生产路径总是按实际 rules_dir 注入。
    """
    text_style = text_style or default_text_style()
    from .engine import FormatterEngine, FormatterPass
    from .passes.indent import run_indent_pass
    from .passes.ifdef import run_ifdef_pass
    from .passes.inst_port import run_inst_port_align
    from .style import load_style

    layout = load_style()  # 布局参数（缩进/行宽，配置驱动）
    iw = layout.get("indent_width", 4)
    mw = layout.get("max_line_width", 100)

    engine = FormatterEngine(style=text_style)
    # 缩进重排 pass（最前：先定缩进，品类/端口对齐再基于新缩进重组行）
    engine.register(FormatterPass(
        name="indent",
        kind="handler",
        handler=lambda lines, ctxs: run_indent_pass(
            lines, ctxs, indent_width=iw, style=text_style
        ),
    ))
    # 条件编译块内容缩进 pass（紧跟单语句头的 ifdef 块内容继承悬挂）
    engine.register(FormatterPass(
        name="ifdef",
        kind="handler",
        handler=lambda lines, ctxs: run_ifdef_pass(
            lines, ctxs, indent_width=iw, style=text_style
        ),
    ))
    # 条件编译指令注释标注 pass（`` `else/`endif `` 补配对宏名，VeriGood 借鉴）
    # 纯文本栈，独立于缩进；幂等（已有注释不重复）。默认关闭（加注释是主动
    # 增强，与保真度对比 ref 冲突），由 [formatter.ifdef_annotate].enabled 控制
    from core.config_registry import ConfigRegistry
    try:
        _ia_enabled = bool(ConfigRegistry.get("formatter.ifdef_annotate.enabled"))
    except (KeyError, RuntimeError):
        # 可选开关：未声明 / 未加载 → 默认关闭（只认这两种，其它异常照抛）
        _ia_enabled = False
    if _ia_enabled:
        engine.register(FormatterPass(
            name="ifdef_annotate",
            kind="handler",
            handler=lambda lines, _: run_ifdef_annotate(lines, style=text_style),
        ))
    if categories is None:
        # 品类定义外部化到语言包 tpc.toml（配置驱动）；未加载时 fallback 默认
        categories = _load_categories_from_config() or DEFAULT_CATEGORIES
    for cat in categories:
        if not cat.get("enabled", True):
            continue
        engine.register(FormatterPass(
            name=cat.get("name", "unknown"),
            kind="category",
            category_cfg={
                "matcher": cat.get("matcher", {}),
                "family": cat.get("family", cat.get("name", "default")),
                "align_port_names": cat.get("align_port_names", False),
                "break_distance": cat.get("break_distance", 3),
            },
            # 量化拒绝准则（ADR-0006 阶段 4b）：参与行少于 2 → 无对齐组可成
            criterion={"min_group_size": 2},
        ))
    # 实例端口对齐 pass（命令式，跟在品类 pass 之后；parser 注入 = AST 辅助：
    # 跨行端口（concat 多行展开等）表达式范围由实例块解析确定）
    engine.register(FormatterPass(
        name="inst_port",
        kind="handler",
        handler=lambda lines, ctxs: run_inst_port_align(
            lines, ctxs, parser=parser, style=text_style
        ),
    ))
    # 宽度控制折行 pass（最后：拆行改变行数，后续无依赖它的 pass；
    # 续行缩进由 wrap 自己管理——indent 的 contexts 对拆出的新行无效）
    from .passes.wrap import run_wrap_pass
    engine.register(FormatterPass(
        name="wrap",
        kind="handler",
        handler=lambda lines, ctxs: run_wrap_pass(
            lines, ctxs, max_width=mw, indent_width=iw, parser=parser,
            style=text_style,
        ),
        # 量化拒绝准则（ADR-0006 阶段 4b）：无超宽行 → 跳过折行遍
        criterion={"max_width": mw},
    ))
    # 超长注释折行 pass（VeriGood wrapComment 借鉴，默认关闭）——折纯 `//` 注释
    # 到 max_width，续行保留 `// ` 前缀；破坏性最小原则，由
    # [formatter.wrap_comments].enabled 控制。升格为 COMMENT 内建遍
    # （ADR-0006 阶段 4b），带 max_width 量化拒绝准则。
    from core.config_registry import ConfigRegistry
    try:
        _wc_enabled = bool(ConfigRegistry.get("formatter.wrap_comments.enabled"))
    except (KeyError, RuntimeError):
        # 可选开关：未声明 / 未加载 → 默认关闭（同 ifdef_annotate）
        _wc_enabled = False
    if _wc_enabled:
        engine.register(FormatterPass(
            name="wrap_comments",
            kind="comment",
            handler=lambda lines, _: run_wrap_comments(
                lines, max_width=mw, style=text_style
            ),
            criterion={"max_width": mw},
        ))
    return engine


# 参数化实例化尾行：`...name(expr)) inst_name (`（参数列表关闭 `)` + 实例名 + 端口开 `(`）
_INST_TAIL_RE = re.compile(r"^(.*)\)\s+(\w+)\s*\($")


def split_inst_tail_lines(lines: list[str]) -> list[str]:
    """拆参数化实例化粘连行：`...) inst_name (` → `...` + `) inst_name (`。

    渲染器常把参数列表关闭 `)` 与实例名、端口开 `(` 粘连成一行，如
    `.STACKADDR(STACKADDR)) picorv32_core (`。ref 风格是参数行 + `) inst_name (` 独立行。

    识别：行尾 `) inst_name (` 且其前部分以 `)` 结尾（即参数关闭 + 参数列表关闭的
    `))` 形态，head 为括号平衡的完整最后一个参数）。只加换行，不改 token。
    """
    out: list[str] = []
    for line in lines:
        s = line.rstrip()
        m = _INST_TAIL_RE.match(s)
        if m:
            head = m.group(1).rstrip()
            # head 须以 `)` 结尾（行内 `))`，参数关闭 + 参数列表关闭相邻），
            # 且为 `.name(...)` 参数形态；括号平衡（完整参数）才拆
            if head.endswith(")") and "." in head and _balanced_parens(head):
                out.append(head)
                out.append(s[len(head):])
                continue
        out.append(line)
    return out


def _balanced_parens(s: str) -> bool:
    depth = 0
    for ch in s:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth < 0:
                return False
    return depth == 0


def split_port_close_lines(
    lines: list[str], categories: list[dict] | None = None
) -> list[str]:
    """拆模块端口尾行：`output name );` → `output name` + `);`（ref picorv32_wb 风格）。

    渲染器常把模块端口关闭符 `);` 粘连到最后一个端口行（如 `output mem_instr );`），
    且该行顶格。这里按 port_dir 品类 matcher（input/output/inout）识别端口尾行，
    把 `);` 拆为独立行（indent 按 port_list_end 对齐 0 级），端口行本身交给后续
    indent/port_dir 对齐统一缩进。只加换行，不改 token。
    """
    if categories is None:
        categories = _load_categories_from_config() or DEFAULT_CATEGORIES
    port_tokens = _port_dir_first_tokens(categories)
    if not port_tokens:
        return list(lines)
    out: list[str] = []
    for line in lines:
        out.extend(_split_port_close_line(line, port_tokens))
    return out


def _port_dir_first_tokens(categories: list[dict]) -> set[str]:
    """端口方向品类（family == port_dir）的 first_token 集。

    只认端口方向品类，防误拆 assignment/declaration 等（如
    `assign z = `MIN(x, y);` 行尾也含 `);`，但 first_token 是 assign）。
    """
    tokens: set[str] = set()
    for cat in categories:
        if cat.get("family") != "port_dir":
            continue
        first = cat.get("matcher", {}).get("first_token")
        if isinstance(first, str):
            tokens.add(first)
        elif isinstance(first, list):
            tokens.update(first)
    return tokens


def _split_port_close_line(line: str, port_tokens: set[str]) -> list[str]:
    """单行拆分：端口尾行 `output name );` → [`output name`, `);`]；其余原样。"""
    s = line.rstrip()
    if not (s.endswith(");") and s.strip()):
        return [line]
    first = s.lstrip().split(None, 1)[0]
    if first not in port_tokens:
        return [line]
    return [s[:-2].rstrip(), ");"]


def format_source(source: str, rules_dir: str, categories: list[dict] | None = None) -> str:
    """一站式格式化**原始文件**：lex → 边界扫描 → 全部 pass（含 ifdef 家族）。

    这是"原始文件入口"：输入是裸 Verilog（可含 `` `define`` / `` `ifdef``）。管线
    `format_generated` 走**另一条契约**（入参是渲染产物 + 整行 marker，预处理构造不可见，
    ifdef 家族不参与）——边界见 `README.md`「两条入口的输入契约」。CLI `tpc format` 走
    管线，不调用本函数。
    """
    from core.config_registry import ConfigRegistry
    ConfigRegistry.load_all(rules_dir, plugins_dir=os.path.join(rules_dir, "plugins"))

    from lexer import Lexer
    from parser import setup_grammar
    from core.define import GrammarRulesRegister

    rules = setup_grammar(rules_dir, GrammarRulesRegister.get_default())
    lexer = Lexer(rules_dir=rules_dir)

    # 先拆粘连行（端口尾行 `name );` + 参数化实例化尾行 `...); inst (`），
    # 再扫描/跑 pass，避免 contexts 错位
    lines = split_port_close_lines(source.split("\n"), categories)
    lines = split_inst_tail_lines(lines)
    split_source = "\n".join(lines)

    # 文本层事实按本次 rules_dir 读取（临时包改声明 → formatter 跟随）
    style = load_text_style(rules_dir)
    from .boundary import BoundaryScanner
    scanner = BoundaryScanner(rules, lexer, style=style)
    contexts = scanner.scan(split_source)

    engine = build_engine(categories, text_style=style)
    formatted = engine.run(lines, contexts)
    # 清理行尾尾随空格（对齐产生的冗余；ref 0 行尾随）
    return "\n".join(l.rstrip() for l in formatted)
