"""Main parser — recursive descent with backtracking.

Orchestrates parsing by coordinating:
    - _production: production element dispatch + matching + end_case
    - attribute_binder: $N path extraction and node assembly
    - block_parser: block/body parsing
    - pratt_parser: Pratt expression parsing (独立库模块)
Doc: docs/language_walkthrough.md（Parser 主引擎：递归下降+回溯）
    - rule_selector: 规则选择 + production 分析 (独立库模块)"""

import sys
from typing import Any
from core.define import (
    Node,
    Token,
    GrammarRule,
    GrammarRulesRegister,
    FileManager,
    ParseError,
)
from core.config_registry import declare_cfg
from core.errors import ConfigError
from ._constants import COMMENT_TOKEN_TYPE, IDENTIFIER_TOKEN_TYPE, ROOT_RULE_NAME
from core.token_protocol import (
    NEWLINE_TOKEN_TYPE,
    SPACE_FOLD_TOKEN_TYPE,
    TRIVIA_TOKEN_TYPES,
)

# ── 配置需求（来自 tpc.toml） ──────────────────────────
# parser.operator_defs
#   #sym:config = [operator]
#   格式: dict — 运算符优先级定义
_operator_defs_cfg = declare_cfg("parser.operator_defs", [], __name__, "_operator_defs_cfg")

# parser.token_categories
#   #sym:config = [token_category]
#   格式: dict — Token 分类映射
_token_categories_cfg: dict = declare_cfg("parser.token_categories", {}, __name__, "_token_categories_cfg")

# parser.skip_types
#   格式: list[str] — 解析时需要跳过的空白/折叠 token 类型
#   默认值 [NEWLINE_TOKEN_TYPE, SPACE_FOLD_TOKEN_TYPE] 是引擎 token 协议的产物（lexer 产出的
#   空白类型，所有语言通用），语言包可不显式声明；有特殊跳过需求时可覆盖。
_skip_types_cfg: list[str] = declare_cfg(
    "parser.skip_types", [NEWLINE_TOKEN_TYPE, SPACE_FOLD_TOKEN_TYPE], __name__, "_skip_types_cfg"
)

# merged inline: ParseContext


class ParseContext:
    """解析上下文，管理解析过程中的所有状态"""

    def __init__(self, tokens: list[Token]) -> None:
        self._snapshot_stack = []
        self.tokens = tokens
        self.token_pointer = 0
        self.match_length = 0
        self.current_node: Node | None = None
        self.current_rule: GrammarRule | None = None
        self.production_pointer = 0
        # 当前规则匹配的起始 token 下标（match_productions 入口登记）——
        # 供「注释前 token 是否属本规则匹配范围」判据用（表达式注释让位闸门）
        self.production_start_ptr = 0

        # 语义路径跟踪
        self.sibling_counter: dict[str, int] = {}  # 规则名 → 自然序
        self.path_stack: list[str] = []  # 当前语义路径栈

        # 符号 store（作用域栈；可选绑定，见 bind_symbol_store）
        self._symbol_store: _ScopeStack | None = None

        self._trial_pratt_sink: set[int] | None = None

    def bind_symbol_store(self, store: "_ScopeStack") -> None:
        """绑定符号 store（作用域栈），使快照/回滚**连带**覆盖它。

        ⚠ **为什么快照必须含符号 store**：回溯的语义是"回到快照那一刻的**全部**
        解析状态"。符号注册（"提前注册"路径）写进 store 后，若快照只记 token/
        节点/规则指针，失败候选注册的名字会留在符号表里，被后续候选的
        `lookup` 读到（依序尝试候选 ⇒ 静默错解，且现场看不出是回滚漏项）。
        绑定后由 `_ScopeStack` 的撤销日志保证**同深度 register 也撤销**
        （栈深度不变、只在当前作用域里注册，正是"失败候选提前注册"的形态）。
        """
        self._symbol_store = store

    def __enter__(self):
        # 进入 with 块时自动创建快照，异常时自动回滚
        snapshot = self.create_snapshot()
        self._snapshot_stack.append(snapshot)
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        del exc_val, exc_tb  # context manager 协议签名参数，本实现不消费
        if not self._snapshot_stack:
            return False
        snapshot = self._snapshot_stack.pop()
        if exc_type is not None:
            self.restore_snapshot(snapshot)
        return False  # 异常继续传播

    def advance_token(self, count=1):
        self.token_pointer += count
        self.match_length += count

    def create_snapshot(self):
        """创建解析状态快照，用于回溯（tuple 比 dict 快 3x）。

        末位 = 符号 store 快照（`_ScopeStack.snapshot()`：栈深度 + 撤销日志长度，
        两次 `len()` 的 O(1) 代价）；未绑定 store（纯词法/单测场景）为 None。
        """
        return (
            self.token_pointer,
            self.match_length,
            self.current_node,
            self.current_rule,
            self.production_pointer,
            self.production_start_ptr,
            self._symbol_store.snapshot() if self._symbol_store is not None else None,
        )

    def restore_snapshot(self, snapshot):
        (self.token_pointer,
         self.match_length,
         self.current_node,
         self.current_rule,
         self.production_pointer,
         self.production_start_ptr,
         symbol_state) = snapshot
        if symbol_state is not None and self._symbol_store is not None:
            self._symbol_store.restore(symbol_state)

    def update_current_node(self, node: Node | None) -> None:
        # current_node 允许 None（畸形输入恢复 old_node 可为 None——
        # fuzz 修复，见 _production.py try_block_rule 失败路径注释）
        self.current_node = node

    def update_current_rule(self, rule: GrammarRule) -> None:
        self.current_rule = rule

    def has_more_tokens(self) -> bool:
        return self.token_pointer < len(self.tokens)

    def peek_token(self, offset=0) -> Token | None:
        """查看指定偏移的token（不移动指针）"""
        pos = self.token_pointer + offset
        return self.tokens[pos] if pos < len(self.tokens) else None


class _ScopeEntry:
    """作用域条目"""

    def __init__(self, name: str, kind: str):
        self.name: str = name
        self.kind: str = kind
        # 本作用域中注册的符号
        self.symbols: dict[str, str] = {}


class _ScopeStack:
    """轻量级作用域栈，供 Parser 在解析过程中实时查询符号。

    与 Analyzer 的后阶段全量分析不同，_ScopeStack 只服务于 Parser 规则选择，
    回溯时需配合 snapshot/restore 回滚。

    scope 声明来源：规则 TOML 中的 [RuleName.analyzer] scope = { ... }。

    ⚠ **为什么 restore 必须撤销"同深度"的 register**：回溯的粒度是"快照位置"，
    不是"作用域深度"——失败候选完全可能在**当前作用域**（栈深度不变）里注册符号
    （"提前注册"路径的典型形态：候选先登记 typedef 名，匹配失败后回滚）。
    只截栈的话同深度注册会留在符号表里，后续候选的 `lookup` 读到失败候选留下的
    名字 ⇒ 依序尝试候选的机制下静默错解。故每次 register 落一条**撤销日志**
    （含被覆盖的原值，供"改过再回滚"精确还原），restore 既截栈也按日志恢复内容。
    """

    def __init__(self) -> None:
        # 根作用域（全局）
        self._stack: list[_ScopeEntry] = [_ScopeEntry("__global__", "global")]
        # 撤销日志：(register 时该作用域在 _stack 中的下标, 名字, 注册前的原值/None)
        self._register_log: list[tuple[int, str, str | None]] = []
        # 状态版本（atom memo 用）：任何符号/作用域变化都 +1，避免跨状态复用结果
        self.version: int = 0

    # ── 快照/恢复（配合 parser 回溯） ──

    def snapshot(self) -> tuple[int, int]:
        """返回可回滚快照 `(栈深度, 撤销日志长度)`——不复制符号表（O(1)）。

        ⚠ 快照是**不透明凭据**，调用方原样交回 `restore`；不要再当作 int 深度用。
        """
        return (len(self._stack), len(self._register_log))

    def restore(self, state: tuple[int, int]) -> None:
        """回滚到 snapshot：截到快照深度 + 撤销快照之后的全部 register。

        "快照之后"按**日志长度**判定而非栈深度，故同深度（未 push/pop）的 register
        同样被撤销；日志里指向已随截栈丢弃的作用域的条目直接跳过（其符号已随
        作用域消失），仍存在的作用域则按"原值/无原值"精确还原。
        """
        depth, log_len = state
        # 快速路径：无变化的快照恢复（回溯失败候选最常见）——不触碰日志/版本
        if depth == len(self._stack) and log_len == len(self._register_log):
            return
        before_depth = len(self._stack)
        before_log = len(self._register_log)
        while len(self._stack) > depth:
            self._stack.pop()
        for scope_idx, name, prev in reversed(self._register_log[log_len:]):
            if scope_idx >= len(self._stack):
                continue  # 条目所属作用域已随截栈丢弃
            symbols = self._stack[scope_idx].symbols
            if prev is None:
                symbols.pop(name, None)
            else:
                symbols[name] = prev
        del self._register_log[log_len:]
        if len(self._stack) != before_depth or len(self._register_log) != before_log:
            self.version += 1

    # ── 作用域管理 ──

    def push(self, name: str, kind: str) -> None:
        self._stack.append(_ScopeEntry(name, kind))
        self.version += 1

    def pop(self) -> None:
        if len(self._stack) > 1:
            self._stack.pop()
            self.version += 1

    # ── 符号注册与查找 ──

    def register(self, name: str, kind: str) -> None:
        """在当前作用域注册符号（留撤销日志，供 `restore` 精确回滚）。"""
        entry = self._stack[-1]
        self._register_log.append((len(self._stack) - 1, name, entry.symbols.get(name)))
        entry.symbols[name] = kind
        self.version += 1

    def lookup(self, name: str) -> str | None:
        """沿作用域链查找符号，返回其 kind，未找到返回 None。"""
        for entry in reversed(self._stack):
            if name in entry.symbols:
                return entry.symbols[name]
        return None

    # ── 查询 ──

    @property
    def depth(self) -> int:
        return len(self._stack)

    @property
    def current(self) -> _ScopeEntry:
        return self._stack[-1]

    def dump(self) -> list[dict]:
        """调试用：导出整个栈。"""
        return [
            {"name": e.name, "kind": e.kind, "symbols": dict(e.symbols)}
            for e in self._stack
        ]


def _load_symbol_namespaces() -> dict[str, list[str]]:
    """从配置注册表收集包声明的符号命名空间（`parser.symbol_namespaces.<ns>`）。

    未 load_all/语言包未声明 ⇒ 空表（`requires_symbol` 门控空转）；跨语言切换时
    配置注册表的 `_loaded` 会整体替换，故不残留上一门语言的命名空间。
    """
    from core.config_registry import ConfigRegistry

    prefix = "parser.symbol_namespaces."
    out: dict[str, list[str]] = {}
    try:
        loaded = ConfigRegistry._loaded
    except AttributeError:  # 极端早调用（模块未就绪）⇒ 空表
        return out
    for key, value in dict(loaded or {}).items():
        if not key.startswith(prefix):
            continue
        ns = key[len(prefix):]
        if isinstance(value, list):
            out[ns] = [str(x) for x in value]
    return out


def _atom_parser_impl(self, _tokens, idx, context):
    """atom_parser 的实际实现（独立函数避免每次 try_pratt_rule 创建闭包）。

    **atom 位置 memo（性能）**：atom 匹配器按最长匹配尝试全部 atom 规则；嵌套
    括号下 `ParenthesizedExpr`/`PostfixExpr`/`CastExpr` 会各自重解析同一内层
    表达式 ⇒ 每层嵌套乘因子（cJSON 实测 2^k，单文件 4.17M 次尝试/58.7s）。
    以 `(token 位置, 作用域版本)` 为键缓存同一 parse 内的 atom 结果：位置相同
    ⇒ token 流相同，作用域版本相同 ⇒ 符号门控结果相同；缓存命中直接复用节点。
    缓存每次 `parse()` 清空；作用域版本在缓存调用前后变化则不写缓存（保守）。
    """
    del _tokens  # atom_parser 回调协议签名参数 (tokens, idx)，本实现只用 idx/context
    cache = getattr(self, "_atom_memo", None)
    key = None
    if cache is not None:
        key = (idx, self.scope_stack.version)
        hit = cache.get(key)
        if hit is not None:
            node, consumed = hit
            context.token_pointer = context.token_pointer
            return node, consumed
    old_ptr = context.token_pointer
    context.token_pointer = idx
    start_ptr = context.token_pointer
    version_before = self.scope_stack.version
    # 最长匹配（2026-08-28，层次化引用交错形态）：原子候选按 production
    # 长度降序尝试，取**消费最多**者——`a[0].b` 时 SelectExpr（吃 a[0]）
    # 有进展但残留 `.b`，HierExpr（吃 a[0].b）更长胜出；`a[0]` 纯下标两
    # 者等长，先试的 SelectExpr 胜（等长取先，AST 形状稳定）。原"第一个
    # 有进展即返回"使 SelectExpr 先命中 → 交错形态残留 token 致语句失败。
    best_node = None
    best_consumed = 0
    for rule in self.atomic_rules:
        snapshot = context.create_snapshot()
        node = self._try_rule_productions(context, rule)
        consumed = context.token_pointer - start_ptr
        if node is not None and consumed > best_consumed:
            best_node = node
            best_consumed = consumed
        context.restore_snapshot(snapshot)
    context.token_pointer = old_ptr
    if best_node is None:
        # 宏通配（引擎协议）：非空体宏调用出现在**原子位**时当作一个
        # 原子（宏节点）——语言包零宏知识（不声明任何槽位），合法性由 linter
        # 的真展开检查兜底。空体宏已由占位阶段改为 trivia。
        from core.define import Node
        from core.token_protocol import MACRO_CALL_TOKEN_TYPE, TRIVIA_TOKEN_TYPES

        toks = context.tokens
        j = start_ptr
        while j < len(toks) and toks[j].type in TRIVIA_TOKEN_TYPES:
            j += 1
        if j < len(toks) and toks[j].type == MACRO_CALL_TOKEN_TYPE:
            tok = toks[j]
            node = Node("MacroCall", content=tok.content)
            # 元数据走 add_attr（Node 的动态属性惯例；直接 setattr 会被静态
            # 检查判为未知属性赋值）
            node.add_attr("_macro_source_text", tok.content)
            node.add_attr("_macro_name", str(tok.content).lstrip("`").split("(")[0])
            node.add_attr("_tok_span", (j, j + 1))
            # consumed 从 idx 起算（含跳过的 trivia），与 pratt 的
            # `idx += consumed` 推进约定一致。
            consumed = j + 1 - start_ptr
            if cache is not None and key is not None and self.scope_stack.version == version_before:
                cache[key] = (node, consumed)
            return node, consumed
        return None, 0
    if cache is not None and key is not None and self.scope_stack.version == version_before:
        cache[key] = (best_node, best_consumed)
    return best_node, best_consumed


def try_pratt_rule(self, context: ParseContext, rule: GrammarRule) -> Node | None:
    """使用 Pratt 解析器解析表达式规则"""
    if not context.has_more_tokens():
        return None

    start = context.token_pointer
    # 实验：stop_tokens 是否冗余（pratt 中缀循环对非运算符本来就会 break）
    stop_tokens = None
    # 入口优先级上限：语言包按规则声明 `pratt_level = "unary"`（不吃中缀）；
    # 非法值 fail-fast，不静默降级成默认层级（否则操作数会吞掉中缀运算符）。
    # ⚠ 未声明时字段默认值是 False（`GrammarRule._set_field_defaults` 的非列表字段
    #   缺省）——故 falsy 一律按 "expression" 处理，只有显式字符串才校验。
    level = getattr(rule, "pratt_level", None) or "expression"
    if level not in ("expression", "unary"):
        raise ConfigError(
            f"规则 {rule.name!r} 的 [parser] pratt_level 取值非法：{level!r}"
            "（允许 \"expression\"（默认，吃全部中缀）/ \"unary\"（只到一元层级））"
        )

    try:
        ast_node, consumed = pratt_parser.parse_with_count(
            context.tokens,
            start,
            self.operator_defs,
            atom_parser=lambda t, i: _atom_parser_impl(self, t, i, context),
            stop_tokens=stop_tokens,
            level=level,
            priority_maps=self._priority_maps,
            # 前缀位置跳过的行内注释（`a + /* c */ b`）经 sink 记录（P1.5
            # 修复 pratt 吞注释；ADR-0013 阶段 A 后 operator 间隙注释已挂
            # 节点 inline_after，sink 仅收无 operator 上下文的残余前缀注释）。
            comment_sink=lambda c: self._record_anchor(c, "inline"),
            # 台账（理解路径判据③）：试建期传入 sink ⇒ 记录 pratt 消费但不建叶子的
            # 运算符 token 下标；非试建期为 None（零开销）
            consumed_sink=getattr(context, "_trial_pratt_sink", None),
        )
    except ValueError as e:
        self._record_fail_site(context, rule=rule.name, reason=f"pratt: {e}")
        self._log_state(f"Pratt 解析: 不适合作为表达式 - {e}")
        return None
    except Exception as e:  # noqa: BLE001 — pratt 解析失败记失败点后继续，最终由上层报错
        self._record_fail_site(context, rule=rule.name, reason=f"pratt: {e}")
        self._log_state(f"Pratt 解析失败: {e}")
        self._warn(f"Pratt 表达式解析失败: {e}")
        return None

    if ast_node is None or consumed == 0:
        self._log_state("Pratt 解析: 未消费任何 token")
        return None

    context.token_pointer = start + consumed
    self._log_state(f"Pratt 解析成功，消耗 {consumed} 个 token")
    return ast_node


from .rule_selector import RuleSelector, build_rule_first_map
import parser.pratt_parser as pratt_parser

# 导入拆分后的模块方法
from .attribute_binder import (
    bind_attributes,
    try_inline_rule,
)
from ._production import (
    process_production_node,
    match_productions,
    rule_frame,
    try_block_rule,
    try_plain_rule,
    try_rule_productions,
    prepare_production,
    check_end_case,
    parse_token,
    parse_call,
    parse_seq,
    parse_choice,
    parse_repeat,
    parse_optional,
    parse_plus,
    collect_following_comments,
)

from .block_parser import (
    parse_sentence,
    resolve_block_rule,
    consume_start_token,
    parse_block_body,
    parse_block,
    collect_line_comments,
)


class Parser:
    """语法分析器 — 将 token 流解析为 AST"""

    # 动态挂载属性：wrap 等消费方现场挂 lexer 供超宽行解析（见 pipeline.format_generated）
    lexer: Any = None

    # 调试日志文件（FileManager.debug_log_file 非空时在 __init__ 设置；类级
    # 默认 None 供静态检查，未设置时读取返回 None）
    debug_log_file: str | None = None

    # 日志级别（阈值 _log_level 过滤低级别调用）
    LOG_TRACE = -1
    LOG_DEBUG = 0
    LOG_INFO = 1
    LOG_WARN = 2
    LOG_ERROR = 3

    # ── 从拆分模块导入的方法绑定 ──
    # attribute_binder
    _bind_attributes = bind_attributes
    _try_inline_rule = try_inline_rule

    # _production (合并 rule_matcher + node_parsers)
    _parse_token = parse_token
    _collect_following_comments = collect_following_comments
    _parse_call = parse_call
    _parse_seq = parse_seq
    _parse_choice = parse_choice
    _parse_repeat = parse_repeat
    _parse_optional = parse_optional
    _parse_plus = parse_plus
    _process_production_node = process_production_node
    _match_productions = match_productions
    _try_rule_productions = try_rule_productions
    _rule_frame = rule_frame
    _try_block_rule = try_block_rule
    _try_plain_rule = try_plain_rule
    _prepare_production = prepare_production
    _check_end_case = check_end_case

    # atom_parser
    _try_pratt_rule = try_pratt_rule

    # block_parser
    parse_sentence = parse_sentence
    _resolve_block_rule = resolve_block_rule
    _consume_start_token = consume_start_token
    _parse_block_body = parse_block_body
    parse_block = parse_block
    _collect_line_comments = collect_line_comments

    def __init__(
        self,
        rules_dir: str | None = None,
        verbose: bool = False,
        log_file: str | None = None,
        rules: dict[str, GrammarRule] | None = None,
        rule_selector: "RuleSelector | None" = None,
        silent: bool = False,
    ) -> None:
        """初始化解析器（分阶段装配，各段见 `_init_*` 方法）。

        Args:
            rules_dir: 语法规则目录（相对路径）。传入时由调用方接管 RuleSelector。
            verbose: 调试日志开关。True 时输出所有级别日志，False 时只输出 WARN/ERROR。
            log_file: 日志文件路径。None 时读 FileManager.debug_log_file，
                        空字符串或 "/dev/null" 类似值表示不写日志。
            rules: 预加载的语法规则表。传入时跳过内部 GrammarRulesRegister 加载。
            rule_selector: 预构建的 RuleSelector。传入时跳过内部创建。
        """
        self._init_flags(verbose, silent)
        self._init_rules(rules)
        self._init_logging(log_file)
        self.statement_rule_names = [
            name
            for name, rule in self.grammar_rules.items()
            if hasattr(rule, "has_pass_end_case") and rule.has_pass_end_case()
        ]
        self._init_pratt_language()
        self._init_skip_types()
        self._init_rule_selector(rules_dir, rule_selector)
        # 规则级早拒用 FIRST（保守子集；见 build_rule_first_map）
        self._rule_first_tokens = build_rule_first_map(self.grammar_rules)
        # 早拒豁免：trivia/skip token＋**全部 `macro.*`**（宏 token 名是开放集，
        # 不能只列 macro.call；前缀判据见 _early_reject_exempt）
        self._first_reject_special = set(self.skip_types) | set(TRIVIA_TOKEN_TYPES)
        # 停点/trace 过滤器（set_trace 设置，按规则名或 token 位置）
        self._trace_rule: str | None = None
        self._trace_token_pos: int | None = None
        # R1：check_end_case 的规则级派生缓存（rule → 是否引用块规则）
        self._prod_refs_block_cache: dict[str, bool] = {}

        self._init_atoms()
        self._init_follows()
        self._init_anchors()

    def _init_flags(self, verbose: bool, silent: bool) -> None:
        """开关与容器字段。"""
        self.verbose = verbose
        # silent：探测性解析（宏体形态分类/提取等）全静默——不输出 WARN/失败报告，
        # 避免污染宿主解析流程的日志与门禁断言（真实语料无 WARN 断言）。
        self.silent = silent
        # 失败现场：token_index → {rule, reason, path}（按位置聚合，有界）
        self._fail_sites: dict[int, dict] = {}
        # 最近一次失败现场报告（退出前保留，供测试/程序化访问）
        self._last_failure_report: dict | None = None
        # 解析是否提前停止（输入未耗尽但无规则可继续）
        self._parse_truncated = False
        # 解析时作用域栈（符号提前注册；C 的 typedef 消歧等 `requires_symbol` 门控用）
        self.scope_stack = _ScopeStack()
        # 包声明的符号命名空间：`parser.symbol_namespaces.<ns>` → kind 列表
        # （tpc.toml 的 `[parser] symbol_namespaces = { ns = [...] }` 经配置注册表
        #   展平成 `<prefix>.<ns>` 键——按前缀收集；未声明 ⇒ 空表 ⇒ 门控空转）
        self.symbol_namespaces: dict[str, list[str]] = _load_symbol_namespaces()

    # ── 解析期符号（声明式注册 + 规则门控；语言知识在 TOML）──

    def _symbol_gate(self, rule: GrammarRule, context: ParseContext) -> bool:
        """规则级符号门控：`[RuleName.parser] requires_symbol` 不通过 ⇒ 规则不可用。

        配置（语言包声明，引擎只做通用查询）：
          `requires_symbol = "namespace"` 或 `{ namespace = "…", skip = ["token.type", …] }`
        语义：跳过 trivia 与 `skip` 声明的 token 后，若下一 token 是标识符，则要求
        `_ScopeStack.lookup(name)` 的 kind ∈ `parser.symbol_namespaces[namespace]`；
        非标识符首 token（关键字类型等）不门控（走无歧义路径）。namespace 未声明
        ⇒ 直接放行（其它语言/未声明包零影响）。
        """
        cfg = getattr(rule, "parser", {}).get("requires_symbol")
        if not cfg:
            return True
        if isinstance(cfg, str):
            namespace, skip = cfg, ()
        elif isinstance(cfg, dict):
            namespace = str(cfg.get("namespace", ""))
            skip = tuple(str(s) for s in (cfg.get("skip") or ()))
        else:
            return True
        kinds = set(self.symbol_namespaces.get(namespace) or ())
        if not kinds:
            return True
        tokens = context.tokens
        i = context.token_pointer
        n = len(tokens)
        skip_types = set(self.skip_types) | set(skip) | {COMMENT_TOKEN_TYPE}
        while i < n and tokens[i].type in skip_types:
            i += 1
        if i >= n:
            return False
        tok = tokens[i]
        if tok.type != IDENTIFIER_TOKEN_TYPE:
            return True
        kind = self.scope_stack.lookup(str(tok.content))
        return kind in kinds

    def _register_symbols(
        self, rule: GrammarRule, node: Node, context: ParseContext
    ) -> None:
        """规则成功后的声明式符号注册（`[RuleName.parser] register`）。

        条目形态（按序取**首个 marker 命中者**）：`{ name_path | name_paths,
        kind, when_marker 可选 }`；路径/取值与 node 绑定同族
        （`parser/attribute_binder.get_attr_by_path`）。注册进当前 `_ScopeStack`
        作用域（帧由 `[Rule.parser] scope` 声明；失败回溯由作用域日志回滚）。
        """
        del context  # 只看规则节点；作用域帧由 rule_frame 维护
        cfg = getattr(rule, "parser", {}).get("register")
        if not cfg:
            return
        entries = cfg if isinstance(cfg, list) else [cfg]
        from .attribute_binder import get_attr_by_path
        from core.define import marker_matches

        for entry in entries:
            if not isinstance(entry, dict):
                continue
            marker = entry.get("when_marker")
            if marker and not marker_matches(node, str(marker)):
                continue
            kind = entry.get("kind")
            if not isinstance(kind, str) or not kind:
                continue
            paths: list[str] = []
            raw_paths = entry.get("name_paths")
            if isinstance(raw_paths, list):
                paths.extend(str(x) for x in raw_paths)
            single = entry.get("name_path")
            if isinstance(single, str) and single:
                paths.append(single)
            for path in paths:
                vals = get_attr_by_path(node, path)
                items = vals if isinstance(vals, list) else [vals]
                for val in items:
                    name = self._leaf_name(val)
                    if name:
                        self.scope_stack.register(name, kind)
            return

    @staticmethod
    def _leaf_name(value: Any) -> str:
        """符号名叶子 → 文本：str 直取；Node 取 `content`/`name`/`value`。"""
        if isinstance(value, str):
            return value
        for attr in ("content", "name", "value"):
            val = getattr(value, attr, None)
            if isinstance(val, str) and val:
                return val
        return ""

    def _init_rules(self, rules: dict[str, GrammarRule] | None) -> None:
        """规则加载：外部注入优先，回退内部自动加载（不可得 → fail-fast）。"""
        self.grammar_rules: dict[str, GrammarRule] = {}
        if rules is not None:
            self.grammar_rules = rules
            return
        try:
            self.grammar_rules = (
                GrammarRulesRegister.get_default().rules_registration()
            )
        except FileNotFoundError as exc:
            # 无注入规则且默认语言包不可得 → 空规则表的 Parser 什么都解析
            # 不了（后续只会报"无规则可继续"），属配置/状态错，fail-fast
            # 报出原因（与 core/config_lifecycle.md「fail-fast」一致）。
            raise ConfigError(
                "[parser] 既无注入语法规则（rules=）也无可用默认语言包："
                f"请先加载语言包（ConfigRegistry.load_all）或显式传入 rules（{exc}）"
            ) from exc

    def _init_logging(self, log_file: str | None) -> None:
        """日志文件（构造参数优先，回退 FileManager 全局配置）与级别阈值。"""
        if log_file is None:
            if FileManager.debug_log_file is not None:
                self.debug_log_file = FileManager.get_full_path(
                    FileManager.debug_log_file
                )
        elif log_file:
            self.debug_log_file = FileManager.get_full_path(log_file)
        # log_file="" 或 "/dev/null" → 不写日志（不设置 self.debug_log_file）
        # 日志级别阈值：无文件且非 verbose → 只留 WARN+（stderr 可见），
        # 修复旧实现把 _log_state 整体替换为空 lambda 导致 WARN 也被吞的问题。
        # verbose → 全级别（TRACE 起）；有日志文件 → INFO 起写文件。
        if self.silent:
            self._log_level = self.LOG_ERROR + 1
        elif getattr(self, "debug_log_file", None) is None and not self.verbose:
            self._log_level = self.LOG_WARN
        elif self.verbose:
            self._log_level = self.LOG_TRACE
        else:
            self._log_level = self.LOG_INFO

    def _init_pratt_language(self) -> None:
        """pratt 侧语言装配：运算符表 / token 分类器。"""
        self.operator_defs = pratt_parser.process_operator_data(_operator_defs_cfg)
        # R1：pratt 优先级表装配期预算一次（原先每次 parse_with_count 重建 4 张表）
        self._priority_maps = pratt_parser._build_priority_maps(self.operator_defs)
        if _token_categories_cfg:
            pratt_parser.install_token_classifier(_token_categories_cfg)

    def _init_rule_selector(
        self, rules_dir: str | None, rule_selector: "RuleSelector | None"
    ) -> None:
        """RuleSelector：外部注入优先；传 rules_dir 时由调用方接管（不建）。"""
        if rule_selector is not None:
            self.rule_selector = rule_selector
        elif rules_dir:
            pass
        else:
            self.rule_selector = RuleSelector(
                self.grammar_rules,
                self.statement_rule_names,
            )

    def _init_skip_types(self) -> None:
        """跳过 token 类型 = 语言配置 + 引擎协议占位 token。"""
        self.skip_types = list(_skip_types_cfg)
        # 引擎协议 trivia 恒定跳过：宏占位 token（空体宏展开为空的"跳过/占位"
        # 形态）不是语言知识——它由引擎协议产生（占位阶段），
        # 因此不放进语言配置 skip_types，而在引擎侧统一追加。
        from core.token_protocol import PLACEHOLDER_TOKEN_TYPE

        if PLACEHOLDER_TOKEN_TYPE not in self.skip_types:
            self.skip_types.append(PLACEHOLDER_TOKEN_TYPE)
        # R1：skip 判定热点每次 `tuple(self.skip_types)` → 装配期一次
        self._skip_types_tuple = tuple(self.skip_types)

    def _init_atoms(self) -> None:
        """原子规则表 + 内置前缀兜底节点名注入 pratt。

        A2：内置前缀兜底节点名与语言包规则名对齐——从"单字面 token production"
        的 is_atom 规则推导 {token_type: 规则名} 注入 pratt（如 literal.string →
        StringLiteral / StringLit，id → Identifier）。语言定义原子规则即自动对齐，
        无对应规则时 pratt 回退内置名（纯兜底）。
        """
        self.atomic_rules: list[GrammarRule] = sorted(
            (
                rule
                for rule in self.grammar_rules.values()
                if getattr(rule, "is_atom", False)
            ),
            key=lambda r: len(r.prods),
            reverse=True,
        )
        _atom_names: dict[str, str] = {}
        for _rule in self.atomic_rules:
            _prods = _rule.prods or []
            if (
                len(_prods) == 1
                and isinstance(_prods[0], str)
                and not _prods[0].startswith("@")
            ):
                _atom_names.setdefault(_prods[0], _rule.name)
        pratt_parser.install_atom_name_map(_atom_names)

    def _init_follows(self) -> None:
        """FOLLOW 集派生缓存（parser/follow.py）：check_end_case 的硬性依据。

        pratt 运算符成员从 token_category 的 operator 分类读取（语言数据，
        前缀成员如 "symbol.base."），注入 is_atom 规则的 FOLLOW。
        """
        _op_cfg = (
            _token_categories_cfg.get("operator", {})
            if isinstance(_token_categories_cfg, dict)
            else {}
        )
        _op_members = (
            list(_op_cfg.get("types", []) or []) if isinstance(_op_cfg, dict) else []
        )
        from .follow import build_follow_index, compute_follows

        self._follows = compute_follows(self.grammar_rules, _op_members)
        # R1：FOLLOW 预编译索引（精确集 + 前缀族）
        self._follow_index = {
            name: build_follow_index(follow)
            for name, follow in self._follows.items()
        }

    def _init_anchors(self) -> None:
        """注释锚点容器与去重集（inline / line 两通道各自独立）。

        inline comment 锚点记录（restore 仅 tpc marker——普通注释进树，
        不再回插）；line comment 锚点（列表结构内被 production skip 吞掉的
        注释，restore 仅 tpc marker 通道）。
        去重（按通道分 key 空间）：parser 回溯会对同一注释重复进入收集点
        （候选规则逐一尝试、production 多次 skip），restore 端本就按
        (text, line) 去重保留首条——收集端同语义去重，消除冗余条目。
        两个锚点列表 restore 时各自独立去重，跨列表不去重（语义保等）。
        """
        self._comment_anchors: list[dict] = []
        self._line_comment_anchors: list[dict] = []
        self._anchor_seen_inline: set[tuple[str, int]] = set()
        self._anchor_seen_line: set[tuple[str, int]] = set()

    def _log_indent(self, context: ParseContext | None = None) -> str:
        """根据当前解析嵌套深度生成缩进前缀"""
        depth = 0
        if context is not None and hasattr(context, "path_stack"):
            depth = len(context.path_stack)
        return "  " * depth

    def _log_state(
        self,
        action: str,
        mode: str = "a",
        level: int = LOG_DEBUG,
        context: ParseContext | None = None,
    ) -> None:
        """带级别的日志记录。支持 action 为 callable 惰性求值。

        级别阈值 _log_level 过滤低级别调用（快速路径，避免空调用开销）；
        无日志文件时 WARN/ERROR 仍输出到 stderr（修复 WARN 被吞）。
        """
        # 快速路径：低于当前阈值级别直接跳过
        if level < getattr(self, "_log_level", self.LOG_INFO):
            return
        log_path = getattr(self, "debug_log_file", None)
        if log_path is None:
            # 无日志文件：WARN 输出到 stderr，其余跳过
            if level >= self.LOG_WARN:
                if callable(action):
                    action = action()
                print(f"[parser] {action}", file=sys.stderr)
            return

        if callable(action):
            action = action()
        if level >= self.LOG_INFO or self.verbose:
            indent = self._log_indent(context) if context else ""
            with open(log_path, mode, encoding="utf-8") as f:
                f.write(f"{indent}[{action}]\n")

    def _warn(self, message: str, context: ParseContext | None = None) -> None:
        """WARN 级日志：由 _log_state 统一输出到日志文件和 stderr"""
        self._log_state(f"WARN: {message}", level=self.LOG_WARN, context=context)

    def set_trace(
        self, rule: str | None = None, token_pos: int | None = None
    ) -> None:
        """设置解析 trace 停点：按规则名或 token 位置过滤。

        命中条件时在 try_rule_productions 入口输出当前解析状态到 stderr
        （token_pointer / 当前 token / 语义路径）——适合观察某个规则或
        位置在回溯中的每次尝试，比逐层日志精准。
        """
        self._trace_rule = rule
        self._trace_token_pos = token_pos

    def _maybe_trace(self, context: ParseContext, rule: str = "") -> None:
        """命中 trace 停点条件时输出当前解析状态（stderr，ASCII）。"""
        if self._trace_rule is None and self._trace_token_pos is None:
            return
        hit_rule = (
            self._trace_rule is not None and bool(rule) and self._trace_rule in rule
        )
        hit_pos = (
            self._trace_token_pos is not None
            and context.token_pointer == self._trace_token_pos
        )
        if not (hit_rule or hit_pos):
            return
        print(
            f"[trace] rule={rule or '?'} pos={context.token_pointer} "
            f"{self._debug_token_info(context)} "
            f"path={'/'.join(context.path_stack)}",
            file=sys.stderr,
        )

    @staticmethod
    def _debug_token_info(context: ParseContext) -> str:
        """返回当前 token 和 token_pointer 的调试信息字符串"""
        if context.has_more_tokens():
            tok = context.peek_token()
            assert isinstance(tok, Token)
            return f"tok='{tok.content}' type={tok.type} idx={context.token_pointer}"
        return f"tok=EOF idx={context.token_pointer}"

    def _skip_tokens(self, context: ParseContext, skip_types: tuple) -> None:
        while context.has_more_tokens():
            cur = context.peek_token()
            if cur and cur.type in skip_types:
                context.advance_token()
            else:
                break

    @staticmethod
    def _restore_current_node(old_node: Node | None, context: ParseContext) -> None:
        if old_node is None:
            context.current_node = None
        else:
            context.update_current_node(old_node)

    def _record_anchor(self, entry: dict, target: str = "inline") -> None:
        """锚点条目收集去重：按 (text, line) 只记首条。

        parser 回溯会对同一注释重复进入收集点（候选规则逐一尝试、production
        多次 skip、parse_token 双收集）——restore 端本就按 (text, line) 去重
        保留首条锚，收集端同语义去重消除冗余（real 语料实测 _line_comment_
        anchors 441→335、_comment_anchors 447→427，均为回溯重复）。

        target: "inline" → _comment_anchors；"line" → _line_comment_anchors。
        两个列表 restore 时各自独立去重，跨列表不去重（语义保等）。
        """
        key = (entry["text"], entry["line"])
        if target == "line":
            if key in self._anchor_seen_line:
                return
            self._anchor_seen_line.add(key)
            self._line_comment_anchors.append(entry)
        else:
            if key in self._anchor_seen_inline:
                return
            self._anchor_seen_inline.add(key)
            self._comment_anchors.append(entry)

    def _mark_comment_collected(self, text: str, line: int) -> None:
        """注释已成 Comment 节点（collect_line_comments 收走）——从 line
        通道消除该注释的冗余簿记：prepare_production 回溯可能已先吞进
        _line_comment_anchors（此时注释由 Comment 节点结构序承载，restore
        existing_lines 本会跳过——条目纯冗余），登记 seen 防后续重复 +
        移除已存在的条目。ADR-0013 单机制：注释进树后不再走时域回插。"""
        key = (text, line)
        self._anchor_seen_line.add(key)
        self._line_comment_anchors[:] = [
            e for e in self._line_comment_anchors if (e["text"], e["line"]) != key
        ]

    def _reset_parse_state(self) -> None:
        """每次解析入口重置跨轮状态（`parse` / `parse_fragment` 共用）。"""
        self._comment_anchors = []
        self._line_comment_anchors = []
        self._anchor_seen_inline = set()
        self._anchor_seen_line = set()
        # 行尾注释去重集合（collect_following_comments 惰性创建）——
        # 跨 parse 复用 Parser 时残留会误跳过同 (text,line) 注释
        self._trailing_seen = set()
        # 行中注释去重（按节点分桶；见 _production._midline_duplicate）——
        # 跨 parse 复用 Parser 时残留会误跳过同位置注释
        self._midline_seen = {}
        # repeat 迭代深度（B1.3 claim 协调，_repeat_loop 维护）——
        # 跨 parse 复用 Parser 时残留会误判 claim 上下文
        self._repeat_iter_depth = 0
        self._atom_memo = {}
        self._fail_sites = {}
        self._last_failure_report = None
        self._parse_truncated = False
        # 符号 store（作用域栈）每次 parse 重建：跨 parse 复用 Parser 时，上一轮
        # 留在 root 作用域里的注册（同深度、不会随 pop 消失）会让本轮 `lookup`
        # 读到过期符号。重建 + 绑定给 context ⇒ 快照/回滚连带覆盖符号（见
        # `ParseContext.bind_symbol_store` 与 `_ScopeStack.restore`）。
        self.scope_stack = _ScopeStack()

    def parse(self, tokens: list[Token]) -> Node | None:
        """解析器的入口：token 流 → AST"""
        self._reset_parse_state()
        context = ParseContext(tokens)
        context.bind_symbol_store(self.scope_stack)

        try:
            # 语义路径：根规则路径入栈（根块规则名从语法树自推导——
            # get_block_rule 优先匿名根块，回退第一个块规则；推导失败
            # 才用 ROOT_RULE_NAME 回退值）
            root_name = self.rule_selector.get_block_rule() or ROOT_RULE_NAME
            context.sibling_counter[root_name] = 1
            context.path_stack.append(f"{root_name}[0]")
            block_node = self.parse_block(context, start_token="")
            context.path_stack.pop()
            if block_node is None:
                self._dump_failure_report(
                    context, reason="parse produced no root block"
                )
            elif self._parse_truncated and self._last_failure_report is None:
                # 解析提前停止（输入未耗尽但无规则可继续）→ 也保留失败现场
                self._dump_failure_report(
                    context, reason="parse truncated (unconsumed tokens)"
                )
            return block_node if block_node else None

        except ParseError:
            # ParseError 已在抛出处打印了详细上下文
            self._dump_failure_report(context, reason="ParseError")
            raise
        except Exception as exc:  # noqa: BLE001 — 解析异常记日志与失败报告后收敛
            self._log_state(f"解析异常: {exc} | token={context.token_pointer}",
                            level=self.LOG_INFO, context=context)
            self._dump_failure_report(context, reason=f"exception: {exc}")
            raise

    def parse_fragment(self, tokens: list[Token], rule_name: str) -> Node | None:
        """片段解析：按**规则名**把 token 子集解析成一棵子树（块 7 P2 增量重解析入口）。

        与 `parse()` 的差别：不扫根候选，直接匹配给定规则；要求 token 恰好吃完
        （尾随 trivia 不计），否则 None（调用方回退更大范围/全量）。规则名来自
        **AST 节点名**（语法配置派生），本方法不含语言知识——片段 = 语法岛本身。
        """
        self._reset_parse_state()
        rule = self.grammar_rules.get(rule_name)
        if rule is None:
            return None
        context = ParseContext(tokens)
        context.bind_symbol_store(self.scope_stack)
        root_name = self.rule_selector.get_block_rule() or ROOT_RULE_NAME
        context.sibling_counter[root_name] = 1
        context.path_stack.append(f"{root_name}[0]")
        try:
            node = self._try_rule_productions(context, rule)
        finally:
            context.path_stack.pop()
        if node is None:
            return None
        self._skip_trailing_trivia(context)
        if context.has_more_tokens():
            return None  # 片段未恰好吃完 → 判不准（调用方回退）
        return node

    def _skip_trailing_trivia(self, context: ParseContext) -> None:
        """跳过片段末尾的 trivia（空白/换行/注释），用于"恰好吃完"判据。"""
        skip = set(self.skip_types) | set(TRIVIA_TOKEN_TYPES)
        while context.has_more_tokens():
            current = context.peek_token()
            if current is None or current.type not in skip:
                return
            context.advance_token()

    def _record_fail_site(
        self,
        context: ParseContext,
        rule: str = "",
        reason: str = "",
        preserve: bool = False,
    ) -> None:
        """记录失败现场：按 token_index 聚合（每个位置保留最新一条）。

        回溯解析中内层失败是常态，此处只做 O(1) dict 写入，不做窗口
        格式化——完整报告（含 token 窗口）在最终失败时由
        _dump_failure_report 一次性生成。

        preserve=True 时若该位置已有记录则不覆盖——用于上层泛化记录
        （如 "sentence"）不覆盖下层更具体的记录（如候选规则名）。
        """
        pos = context.token_pointer
        if preserve and pos in self._fail_sites:
            return
        self._fail_sites[pos] = {
            "rule": rule,
            "reason": reason,
            "path": "/".join(context.path_stack),
        }

    def _dump_failure_report(
        self, context: ParseContext, reason: str = ""
    ) -> None:
        """输出失败现场报告：位置 + token 窗口 + 失败点信息（退出前保留）。

        只在"所有路径失效、即将放弃"时调用一次；报告同时存入
        _last_failure_report 供测试/程序化访问。
        """
        from core.debug_report import build_failure_report, render_failure_report

        pos = context.token_pointer
        site = self._fail_sites.get(pos)
        if site is None and self._fail_sites:
            # 失败位置无记录：回退到最近的失败现场
            nearest = min(self._fail_sites, key=lambda k: abs(k - pos))
            site = self._fail_sites[nearest]
        report = build_failure_report(
            position=pos,
            tokens=getattr(context, "tokens", None),
            reason=reason or (site or {}).get("reason", ""),
            rule=(site or {}).get("rule", ""),
            path=(site or {}).get("path", ""),
            extra={
                "match_length": context.match_length,
                "fail_sites": len(self._fail_sites),
            },
        )
        self._last_failure_report = report
        if not getattr(self, "silent", False):
            print(render_failure_report(report), file=sys.stderr)
