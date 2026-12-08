"""checks.py — 声明式检查规则执行器（L1 声明层，规则=数据）。

在 analyzer 遍历结束后（post-pass 时机，与 inst_check 同形态）对
已收集的符号表按 kind 分发 [[checks]] 规则表，pattern 判定 + message
模板插值，向 context.report 报诊断。

零语言知识：kind 分发键、pattern、message 全部来自语言包插件目录
`rules/*.toml`（core/check_registry 加载）。引擎只做通用执行——
符号 kind 与规则 kind 字符串匹配、正则判定、{var} 模板插值。

执行时机：AnalysisTraversal._run_postpasses 之后由框架调用
（check_rules_pass）；也可被插件 postpass 显式调用（fn(analyzer, ctx)）。

postpass 规则共用同一激活/元数据面（0.1.5 块 10 / T4-D1）：
    `active_rule_records(analyzer, context)` = 当前文件生效的规则记录
    （激活集 + per_file 豁免 + severity 覆盖后的 id→记录）；postpass 用
    `report_rule(analyzer, context, "CODE", ...)` 报告——code/level/message
    全来自记录，用户配置的 enabled/overrides/per_file 对 postpass 规则
    与声明式规则语义一致。规则表以哨兵 `kind = "__postpass__"` 登记
    （声明式符号分发永不命中，判定由 postpass 做）。

规则形态（两种，可并存）：
    1. 纯声明式：kind + pattern（正则匹配符号名）——引擎直接判定
    2. handler 兜底：规则带 handler 字段（"file.py:fn"，L2 脚本），
       声明式 pattern 判定不足以表达时由脚本做复杂判定；脚本签名
       fn(symbol, rule, context) -> str | None（返回 None = 通过，
       返回消息文本 = 报诊断；消息可含 {var} 由引擎统一插值）
Doc: analyzer/semantic_checks.md（L1 声明式 schema + 执行器）
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from typing import Any, Callable

from core.define import Node
from core.check_registry import (
    get_check_rules,
    get_rules_for_kind,
    load_user_check_config,
)
from core._protocol import CTX_ANALYZED_FILE
from core.errors import ConfigError

# handler 缓存：{插件目录: {规则 id: (module, fn)}}——handler 是插件
# 目录内脚本（_name_check.py:check_module），跨 analyze 复用模块对象
# （与 plugin_loader._load_python_handlers 同幂等语义）。
_HANDLER_CACHE: dict[str, dict[str, tuple[Any, Callable]]] = {}


def _plugins_dir_of(analyzer) -> str:
    """analyzer 的语言包插件目录（无 rules_dir 时为空串）。"""
    rules_dir = getattr(analyzer, "_rules_dir", None)
    if not rules_dir:
        return ""
    return os.path.join(rules_dir, "plugins")


def active_rule_ids(analyzer) -> set:
    """当前启用的规则 id 集合（postpass 插件复用同一激活逻辑）。

    注入（analyzer._checks_enabled，评测/测试显式启用）> 用户配置显式
    enabled（"不选即关"）> default=true 的规则 ∪ 被 overrides/per_file
    引用的规则（引用即启用）。规则 id 全量来自 [[checks]] 注册表。
    """
    injected = getattr(analyzer, "_checks_enabled", None)
    if injected is not None:
        return set(injected)
    pdir = _plugins_dir_of(analyzer)
    user_cfg = load_user_check_config(plugins_dir=pdir)
    enabled = user_cfg.get("enabled")
    if enabled is not None:
        return set(enabled)
    referenced = set(user_cfg.get("overrides", {})) | {
        rid
        for spec in user_cfg.get("per_file", {}).values()
        for rid in (spec or {}).get("disabled", [])
    }
    active = {
        r.get("id", "")
        for r in get_check_rules(plugins_dir=pdir)
        if r.get("default", True)
    }
    active |= referenced
    return active


@dataclass(frozen=True)
class _RuleScope:
    """一次 postpass 的规则生效范围（跨符号复用）。"""

    plugins_dir: str              # 语言包插件目录（规则表加载根）
    active: set                   # 启用规则 id 集
    overrides: dict               # 用户 severity 覆盖 {rid: {severity: ...}}
    per_file: dict                # 文件 glob 豁免 {rid: [glob, ...]}
    file_ctx: str | None          # 符号/分析文件代表路径（per_file 匹配用）


def active_rule_records(analyzer, context=None) -> dict[str, dict]:
    """当前生效规则的完整记录（id → 记录；postpass 与声明式共用）。

    激活语义与 `active_rule_ids` 相同（注入 > 用户 enabled > default），
    并在此之上应用 P4 的两层：
      - `overrides`：severity 覆盖写进返回记录（副本，不改全局表）；
      - `per_file`：context 对应分析文件被 glob 豁免的规则整体剔除。

    Args:
        analyzer: 分析器（`_rules_dir` / `_checks_enabled`）。
        context: 可选 `AnalysisContext`（给出当前分析文件路径；缺省 = 无文件
            上下文，per_file 不生效）。

    Returns:
        dict: 规则 id → 生效记录。结果按 analyzer 缓存（一次分析内多次取用
        零成本；file_ctx 变化时重算）。
    """
    file_ctx = _context_file(context) if context is not None else None
    cached = getattr(analyzer, "_rule_records_cache", None)
    if cached is not None and cached[0] == file_ctx:
        return cached[1]
    scope = _rule_scope(analyzer, file_ctx)
    records: dict[str, dict] = {}
    for rule in get_check_rules(plugins_dir=scope.plugins_dir):
        rid = rule.get("id", "")
        if not rid or rid not in scope.active:
            continue
        if _disabled_for_file(rid, scope.file_ctx, scope.per_file):
            continue
        records[rid] = _with_override(rule, scope.overrides.get(rid))
    analyzer._rule_records_cache = (file_ctx, records)
    return records



# ── 生成条件未决（TODO §3.3）─────────────────────────────────────────
# 条件 generate（if/case）的某个分支是否会被 build，取决于参数/常量求值：
# 未精化时无法判定 ⇒ 分支内的 error 级发现降为 warning（保守：宁缺勿假），
# 与 astli 的 Generated::Never/Maybe/Always 同构（我们只有 Maybe 的一侧）。
_GENERATE_REGION_NODES = ("GenerateBlock", "GenerateRegion")
_GENERATE_CONDITIONAL_NODES = (
    "IfBlock",
    "CaseBlock",
    "GenerateIfDecl",
    "GenerateCaseDecl",
)


def _uncertain_generate_ids(analyzer) -> set[int]:
    """条件 generate 子树内全部节点的 id（按 analyzer 缓存，只走一遍 AST）。"""
    cached = getattr(analyzer, "_uncertain_generate_ids", None)
    if cached is not None:
        return cached
    ids: set[int] = set()
    root = getattr(analyzer, "_ast", None)

    def walk(n, inside: bool, in_region: bool) -> None:
        name = getattr(n, "node_name", "")
        # generate … endgenerate 里的 if/case 解析成 IfBlock/CaseBlock（体裁内块），
        # 单语句形态是 GenerateIfDecl/GenerateCaseDecl——两种都算条件生成。
        conditional = name in _GENERATE_CONDITIONAL_NODES and (
            in_region or name.startswith("Generate")
        )
        now = inside or conditional
        if now:
            ids.add(id(n))
        region = in_region or name in _GENERATE_REGION_NODES
        # 用引擎统一的子节点迭代（跨所有属性，Normalize 后形态多样：
        # if/case 的体不在 sub_node 上）。
        if isinstance(n, Node):
            for c in n.iter_children():
                walk(c, now, region)
            return
        for field in ("sub_node", "body"):
            child = getattr(n, field, None)
            items = child if isinstance(child, list) else ([child] if child is not None else [])
            for c in items:
                if hasattr(c, "node_name"):
                    walk(c, now, region)

    if root is not None:
        walk(root, False, False)
    analyzer._uncertain_generate_ids = ids
    return ids

def report_rule(
    analyzer,
    context,
    rid: str,
    *,
    node=None,
    related=None,
    variant: str | None = None,
    **values,
) -> None:
    """按规则记录报告一条 postpass 诊断（code/level/message 全来自记录）。

    规则未激活 → 静默返回（"不选即关"）；规则 id 未在规则表声明 → ConfigError
    （拼写错误静默不报比报错更危险，ADR-0003）。message 支持 `{name}` 插值；
    `variant` 取 `[checks.messages]` 里的具名模板（同一规则多报告点，如
    W201 的赋值/端口连接两种文案），缺变体 fail-fast。
    """
    records = active_rule_records(analyzer, context)
    rule = records.get(rid)
    if rule is None:
        _ensure_declared(analyzer, rid)
        return
    level = str(rule.get("severity", "warning"))
    if level == "error" and node is not None and id(node) in _uncertain_generate_ids(analyzer):
        # 条件 generate 分支可能不被 build（TODO §3.3）：error → warning。
        level = "warning"
    context.report(
        rule_message(rule, variant, values),
        code=rid,
        level=level,
        node=node,
        related=related,
    )


def rule_message(rule: dict, variant: str | None = None, values: dict | None = None) -> str:
    """规则 message 模板 → 诊断文本（`{var}` 插值；未知占位符原样保留）。"""
    if variant is None:
        template = rule.get("message", "")
    else:
        variants = rule.get("messages") or {}
        template = variants.get(variant)
        if not isinstance(template, str) or not template:
            raise ConfigError(
                f"[checks] 规则 '{rule.get('id', '')}' 缺 message 变体 "
                f"'{variant}'（已声明: {sorted(variants)}）"
            )
    return _fill_template(template, values or {})


def check_rules_pass(analyzer, context) -> None:
    """postpass 入口：遍历后对所有符号按 kind 分发声明式规则。

    从 analyzer.all_symbols（遍历期 symbol_declare 原语收集）取符号，
    按 sym.kind 查规则表，pattern 判定 / handler 兜底，报诊断。
    无规则表（语言包未声明 rules/）时零开销返回。
    规则生效范围（规则表定位 + P4 用户配置 + 文件上下文）见 `_rule_scope`。
    """
    symbols = getattr(analyzer, "all_symbols", None) or []
    if not symbols:
        return
    scope = _rule_scope(analyzer, _file_context(symbols))

    # 规则表按插件目录加载（语言包 rules/）；缓存由 check_registry 管理
    for sym in symbols:
        _check_symbol(sym, scope, context)


def _rule_scope(analyzer, file_ctx: str | None) -> _RuleScope:
    """装配本次 postpass 的规则生效范围。

    规则表定位：analyzer._rules_dir（grammar/<lang>/）下的 plugins/；
    未指定（None）用默认包。
    P4 用户配置（config/tpc_config.json checks 段）：enabled 未列出 =
    关闭（"不选即关"，见 `active_rule_ids`）；overrides severity 覆盖；
    per_file 文件 glob 豁免（disabled 列表）。
    """
    plugins_dir = _plugins_dir_of(analyzer)
    user_cfg = load_user_check_config(plugins_dir=plugins_dir)
    return _RuleScope(
        plugins_dir=plugins_dir,
        active=active_rule_ids(analyzer),
        overrides=user_cfg.get("overrides", {}),
        per_file=user_cfg.get("per_file", {}),
        file_ctx=file_ctx,
    )


def _context_file(context) -> str | None:
    """context.extra 里的当前分析文件（无则 None——per_file 不参与）。"""
    extra = getattr(context, "extra", None)
    if not isinstance(extra, dict):
        return None
    return extra.get(CTX_ANALYZED_FILE) or None


def _ensure_declared(analyzer, rid: str) -> None:
    """规则 id 未激活时区分"未声明"（配置错误）与"已声明但关着"（正常）。"""
    plugins_dir = _plugins_dir_of(analyzer)
    declared = {r.get("id", "") for r in get_check_rules(plugins_dir=plugins_dir)}
    if rid not in declared:
        raise ConfigError(
            f"[checks] 规则 id '{rid}' 未在规则表声明"
            "（postpass 报告的码须先在 rules/*.toml 登记）"
        )


def _check_symbol(sym, scope: _RuleScope, context) -> None:
    """单个符号：按 kind 取规则表，逐条过滤生效性后应用。

    三层过滤：规则表无该 kind → 跳过；规则未启用（默认关）→ 跳过；
    规则被 per_file glob 豁免 → 跳过。通过者应用 severity 覆盖后执行。
    """
    rules = get_rules_for_kind(sym.kind, plugins_dir=scope.plugins_dir)
    if not rules:
        return
    name = getattr(sym, "name", "") or ""
    if not name:
        return
    for rule in rules:
        rid = rule.get("id", "")
        if rid not in scope.active:
            continue  # 未启用（默认关 / 不选即关）
        if _disabled_for_file(rid, scope.file_ctx, scope.per_file):
            continue  # per_file 豁免
        _apply_rule(sym, _with_override(rule, scope.overrides.get(rid)), name, context)


def _file_context(symbols) -> str | None:
    """取符号文件的代表路径（per_file glob 匹配用）。

    ProjectChecker 路径给节点挂了 _file；单文件 analyze 无文件上下文
    （None = 不参与 per_file 豁免）。取第一个有 _file 的符号。
    """
    for sym in symbols:
        node = getattr(sym, "decl_node", None)
        f = getattr(node, "_file", None)
        if f:
            return f
    return None


def _disabled_for_file(rid: str, file_ctx: str | None, per_file: dict) -> bool:
    """per_file glob 豁免：符号文件匹配 glob → disabled 含 rid → 跳过。"""
    if not per_file or not file_ctx:
        return False
    for glob_pat, spec in per_file.items():
        disabled = (spec or {}).get("disabled", [])
        if rid not in disabled:
            continue
        if _glob_match(glob_pat, file_ctx):
            return True
    return False


def _glob_match(glob_pat: str, path: str) -> bool:
    """文件 glob 匹配（路径尾部语义，同 pathlib.PurePath.match）。

    pattern 是相对 glob（如 `tb/*.sv`、`**/tb_*.v`）——匹配文件路径的
    尾部（不要求从根锚定），符合 Ruff per-file-ignores 语义。`**` 递归
    段通配。Windows 路径反斜杠归一为 `/`。
    """
    from pathlib import PurePosixPath

    pat = glob_pat.replace("\\", "/").strip("/")
    norm = path.replace("\\", "/")
    if not pat:
        return False
    # ** 递归：拆成前缀段 + 尾部模式，任一尾部匹配即豁免
    if "**" in pat:
        head, _, tail = pat.partition("**")
        head = head.strip("/")
        tail = tail.strip("/")
        if tail:
            return PurePosixPath(norm).match("*" + tail) or (
                PurePosixPath(norm).match(tail) if "/" in tail else PurePosixPath(norm).name == tail
            )
        # 纯 ** 前缀：匹配任意深度的尾部段
        return PurePosixPath(norm).match(head + "*")
    # 相对 glob：路径尾部匹配（把 pattern 作为尾部后缀，前面任意）
    return PurePosixPath(norm).match(pat) or PurePosixPath(norm).match(
        "*" + ("/" + pat if "/" in pat else "")
    )


def _with_override(rule: dict, override: dict | None) -> dict:
    """应用用户 severity 覆盖（规则副本，不改全局表）。"""
    if not override:
        return rule
    merged = dict(rule)
    sev = override.get("severity")
    if sev:
        merged["severity"] = sev
    return merged


def _apply_rule(sym, rule: dict, name: str, context) -> None:
    """对单个符号应用单条规则（pattern 判定 / handler 兜底）。"""
    rid = rule.get("id", "")
    severity = rule.get("severity", "warning")
    message_tpl = rule.get("message", "")

    pattern = rule.get("pattern")
    if pattern:
        if re.match(pattern, name):
            return  # 通过
        context.report(
            _interpolate(message_tpl, sym, name, rule),
            code=rid,
            level=severity,
            node=sym.decl_node,
        )
        return

    handler_spec = rule.get("handler")
    if handler_spec:
        msg = _call_handler(handler_spec, rule, sym, context)
        if msg:
            context.report(
                _interpolate(msg, sym, name, rule),
                code=rid,
                level=severity,
                node=sym.decl_node,
            )
        return

    # 既无 pattern 也无 handler：纯 kind 分发规则（仅登记不判定）——
    # 允许（如分类占位规则），引擎零判定。
    return


def _interpolate(tpl: str, sym, name: str, rule: dict) -> str:
    """message 模板插值：{name} / {kind} / {pattern} / {id} / {severity}。

    未知占位符原样保留（不抛错——模板是语言包数据，缺字段不该炸引擎）。
    """
    mapping = {
        "name": name,
        "kind": getattr(sym, "kind", ""),
        "pattern": rule.get("pattern", ""),
        "id": rule.get("id", ""),
        "severity": rule.get("severity", ""),
    }
    return _fill_template(tpl, mapping)


class _KeepMissing(dict):
    """缺键的插值映射：未知占位符保留 `{key}`（不抛 KeyError）。"""

    def __missing__(self, key):
        return "{" + key + "}"


def _fill_template(template: str, values: dict) -> str:
    """`{var}` 模板填充（未知占位符原样保留；畸形模板原样返回）。"""
    try:
        return str(template).format_map(_KeepMissing(values))
    except (IndexError, ValueError):
        return str(template)


def _call_handler(handler_spec: str, rule: dict, sym, context) -> str | None:
    """调用 L2 脚本 handler（'file.py:fn'），返回消息文本或 None。

    handler 签名：fn(symbol, rule, context) -> str | None
    （返回 None = 通过；str = 诊断消息，引擎统一插值 + 报告）。
    fail-fast：声明了但模块/函数缺失直接报错（ADR-0003），
    不静默降级（静默 = 检查静默失效，比报错更危险）。
    """
    if ":" not in handler_spec:
        raise ValueError(
            f"[checks] handler 声明格式应为 'file.py:fn'，收到: {handler_spec!r}"
        )
    fname, fn_name = handler_spec.split(":", 1)
    # handler 模块路径：相对插件 rules/ 所在目录（规则文件旁），按
    # core/plugin_loader._load_python_handlers 同形态加载
    rule_dir = _rule_dir_of(rule)
    fn = _get_handler_fn(rule_dir, fname, fn_name)
    return fn(sym, rule, context)


def _rule_dir_of(rule: dict) -> str:
    """规则来源目录（check_registry 加载时未记录路径，从规则字段反查）。"""
    return rule.get("_dir", "")


def _get_handler_fn(rule_dir: str, fname: str, fn_name: str) -> Callable:
    """按 (插件目录, file.py, fn) 解析 handler 函数（带缓存，幂等）。"""
    if not rule_dir:
        raise ValueError("[checks] 规则缺 _dir（handler 需要相对插件目录定位）")
    import importlib.util
    import os
    import sys

    key = rule_dir
    cache = _HANDLER_CACHE.setdefault(key, {})
    cache_key = f"{fname}:{fn_name}"
    if cache_key in cache:
        return cache[cache_key][1]

    hpath = os.path.join(rule_dir, fname)
    if not os.path.isfile(hpath):
        raise ValueError(f"[checks] handler 模块不存在: {hpath}")
    mod_name = f"_checks_{os.path.basename(rule_dir)}_{fname.replace('.', '_')}"
    if mod_name in sys.modules:
        mod = sys.modules[mod_name]
    else:
        spec = importlib.util.spec_from_file_location(mod_name, hpath)
        if not spec or not spec.loader:
            raise ValueError(f"[checks] handler 模块加载失败: {hpath}")
        mod = importlib.util.module_from_spec(spec)
        sys.modules[mod_name] = mod
        spec.loader.exec_module(mod)
    fn = getattr(mod, fn_name, None)
    if fn is None or not callable(fn):
        raise ValueError(
            f"[checks] handler 函数 {fn_name} 不存在于 {fname}（{hpath}）"
        )
    cache[cache_key] = (mod, fn)
    return fn
