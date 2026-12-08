"""
scanner.py — 两阶段 Linter 编排器。

发现阶段（`linter/discovery.py`，语言无关推导层）：
    token 流 → 轻量语法结构树（linter.checker.DiscoveredNode）

检查阶段（checkers/）：
    每个节点实例化对应 Checker，扁平 validate，合并错误
        boundary.py    — 块边界配对（原 P1）
        macro_token.py — 非法 token（原 P0）
        statement.py   — 语句结构（从 production 编译）
        expression.py  — 表达式（借力 parser pratt）

每层可独立开关。LinterScanner(...) 构造时通过 enable_phase0/1/2 控制。

Doc: linter/linter_architecture.md
"""

import os

from core.define import GrammarRule
from core.config_registry import ConfigRegistry, declare_cfg
from core.errors import ConfigError
from core.token_protocol import (
    BRACKET_L_PREFIX,
    BRACKET_R_PREFIX,
    KEYWORD_PREFIX,
    bracket_left,
    bracket_right,
)
from lexer import Lexer
from parser import setup_grammar
from preprocessor._expand import scan_directives, expand_tokens, _load_config
from linter.discovery import Discovery
from linter.discovery_shape import is_stmt_container
from linter.grammar_slicer import build_slice_tree

from . import LintDiagnostic, Position, token_span
from .checker import CheckerRegistry
from .checkers.boundary import BoundaryChecker
from .checkers.macro_hygiene import MacroHygieneChecker
from .checkers.macro_token import MacroTokenChecker
from .hints import load_token_hints
from .macro_syntax import macro_syntax_diagnostics
from .checkers.statement import StatementChecker
from .checkers.expression import ExpressionChecker
from .checkers.style import StyleChecker

# linter.macro_hygiene
#   #sym:config = [macro_hygiene]
#   格式: dict — { enabled, define_directive, undef_directive,
#                  nettype_directive, nettype_restore, continuation }
# 语言包未声明（或 enabled=false）→ MH 检查器不注册（零开销）。
# 关键字缺省 → 对应子检查自行跳过（见 MacroHygieneChecker）。
_macro_hygiene_cfg: dict = declare_cfg(
    "linter.macro_hygiene", {}, __name__, "_macro_hygiene_cfg"
)

# linter.style_check
#   #sym:config = [style_check]
#   格式: dict — { enabled, trailing_whitespace, tab_character }
#   行宽上限不在本段：单一来源 = [renderer].style.line_width（与折行阈值共读；
#   旧键 max_line_width 出现 → fail-fast，不留双源）。
# 语言包未声明（或 enabled=false）→ ST 检查器不注册（零开销）——
# 与 MH 的区别：ST 子检查以布尔开关驱动（无“关键字缺省即空转”形态），
# 故缺省取 False（未声明的语言包明确不检，而非注册后空转）。
_style_check_cfg: dict = declare_cfg(
    "linter.style_check", {}, __name__, "_style_check_cfg"
)


def _seq_end_tokens(
    feat: dict, excludes: dict[str, set[str]], separators: frozenset[str]
) -> set:
    """seq 的末尾 token 集（= 末元素的末尾集）。

    顺带做排除推导：逐位比较"上一元素的末尾集 × 当前元素的起始集"，命中
    `(声明的子句分隔符, keyword.X)` 相邻对即登记 X 的前驱排除该分隔符。
    分隔符来自语言包 `[discovery].clause_separators`（ADR-0025），引擎不写死 token 名。
    """
    ends = {None}
    for item in feat.get("items", []):
        starts = _feature_end_tokens(item, excludes, separators)
        for e in ends:
            for st in starts:
                if st and e in separators and st.startswith(KEYWORD_PREFIX):
                    excludes.setdefault(st, set()).add(e)
        ends = starts
    return ends


def _feature_end_tokens(
    feat, excludes: dict[str, set[str]], separators: frozenset[str]
) -> set:
    """返回 feature 可能的末尾 token 集合（call 截断）。"""
    if feat is None:
        return {None}
    typ = feat.get("type")
    if typ == "token":
        return {feat.get("token_type", "")}
    if typ == "call":
        return {None}
    if typ == "seq":
        return _seq_end_tokens(feat, excludes, separators)
    if typ in ("repeat", "optional", "plus"):
        return _feature_end_tokens(feat.get("elem"), excludes, separators) | {None}
    if typ == "choice":
        acc = set()
        for alt in feat.get("alternatives", []):
            acc |= _feature_end_tokens(alt, excludes, separators)
        return acc
    return {None}


def _derive_opener_prev_excludes(
    tree: dict, separators: frozenset[str]
) -> dict[str, frozenset[str]]:
    """语法推导块 opener 的非起始前驱 token 集（供 BoundaryChecker）。

    production 树中 (声明的子句分隔符, keyword.X) 相邻 token 对（X 是块
    opener）→ X 的前驱排除该分隔符：该位置的 X 是子句终结形态（如 config
    插件的 use 子句 `use lib.cell:config`），不是块起始。BoundaryChecker
    压栈时命中排除即不压——避免 `:config` 被当 config 块 opener 造成
    unclosed 误报。分隔符来自 `[discovery].clause_separators`（ADR-0025）。
    """
    excludes: dict[str, set[str]] = {}
    for info in tree.values():
        if not isinstance(info, dict):
            continue
        for prod in info.get("prods", []):
            _feature_end_tokens(prod, excludes, separators)
    return {k: frozenset(v) for k, v in excludes.items()}


def _register_discovery_checkers(scanner, tokens, registry) -> None:
    shape = scanner._discovery._shape

    def register(node) -> None:
        # 父检查器让位判据 = 声明的括号定界语句容器（ADR-0025 D3：与发现层
        # `_discover_bracket` 共用 `is_stmt_container` 单一口径）
        if node.children and is_stmt_container(shape, scanner._tree, node.rule):
            for child in node.children:
                register(child)
            return
        registry.add(
            StatementChecker(
                node.rule,
                node.start,
                node.end,
                scanner._matcher,
            )
        )
        for child in node.children:
            register(child)

    for node in scanner._discovery.discover(tokens):
        register(node)


class LinterScanner:
    def __init__(
        self,
        rules_dir: str,
        ext_dirs: list[str] | None = None,
        enable_phase0: bool = True,
        enable_phase1: bool = True,
        enable_phase2: bool = True,
        register=None,
        trace_discovery: bool | None = None,
    ):
        """register: GrammarRulesRegister 实例。默认全局单例；多语言场景
        （如 c4 测试）应传独立实例——单例的 self.rules 累积多目录规则，
        切语言时旧语言规则会混入新语言规则表。
        trace_discovery: 消歧决策 trace 开关（None = 环境变量
        TPC_LINT_TRACE；True/False 显式覆盖）——classify 返回非预期结果
        时输出 Level 1/Level 2 决策过程到 stderr 定位。"""
        self._rules_dir = rules_dir
        ext_list = ext_dirs or []
        # 档位跟随（ADR-0023 的"登记 + 跟随"）：`load_all(enabled=None)` 会把该包档位
        # 重置成包内清单 ⇒ 先按 `load_language(enabled=…)` 登记过的档位显式传入，
        # 否则"引擎级切档"只对 parse 生效、linter 路径静默回到默认档（档位泄漏）。
        # 非语言包目录（临时目录/低层契约）`tier_state` 返回空元组，行为与原先一致。
        _, active_tier = ConfigRegistry.tier_state(rules_dir)
        ConfigRegistry.load_all(
            rules_dir,
            ext_dirs=ext_list,
            plugins_dir=os.path.join(rules_dir, "plugins"),
            enabled=list(active_tier),
        )
        from core.define import GrammarRulesRegister

        if register is None:
            register = GrammarRulesRegister.get_default()
        rules = setup_grammar(
            rules_dir, register, ext_dirs=ext_list
        )
        self._tree = build_slice_tree(rules)
        self.lexer = Lexer(rules_dir=rules_dir, ext_dirs=ext_list)

        self._macro_prefix, _ = _load_config(rules_dir)
        # 语言包声明的「超出本包范围构造」提示表（token 文本 → 提示）；未声明 ⇒ {}。
        self._token_hints = load_token_hints(rules_dir)

        # ── 动态收集 block 起止符 ─────────────────
        _openers, _closers, self._block_pairs = self._build_block_delimiters(rules)

        # 括号配对单一来源：lexer.bracket_map（规则侧 bracket bound 已移除，
        # 括号由 [bracket].pairs 统一定义）。括号同时加入 block 起止符集，
        # 使 BoundaryChecker 的栈式配对与 matcher 的括号上下文检查正常生效。
        _raw_pairs = ConfigRegistry._loaded.get("lexer.bracket_map", {}).get("pairs", [])
        _bracket_pairs: dict[str, set[str]] = {}
        # 按**字符**定位配对（同 `core/utils.square_bracket_types` 判据：字符是
        # 词法数据，不依赖配对命名）。
        for _open_char, _close_char, _name in _raw_pairs:
            _lt = bracket_left(_name)
            _rt = bracket_right(_name)
            _openers.add(_lt)
            _closers.add(_rt)
            _bracket_pairs.setdefault(_rt, set()).add(_lt)

        self._block_openers = frozenset(_openers)
        self._block_closers = frozenset(_closers)
        for _rt, _ls in _bracket_pairs.items():
            self._block_pairs.setdefault(_rt, set()).update(_ls)
        self._bracket_openers = frozenset(
            t for t in self._block_openers if t.startswith(BRACKET_L_PREFIX)
        )
        self._bracket_closers = frozenset(
            t for t in self._block_closers if t.startswith(BRACKET_R_PREFIX)
        )
        self._all_bracket_openers = self._bracket_openers
        self._all_bracket_closers = self._bracket_closers

        # 表达式检查器（借力 pratt）+ 共享规则匹配器
        from parser.pratt_parser import process_operator_data

        raw_ops = ConfigRegistry._loaded.get("parser.operator_defs", [])
        self._expr_checker = ExpressionChecker(process_operator_data(raw_ops))
        from .checkers.matcher import RuleMatcher

        self._matcher = RuleMatcher(
            self._tree,
            self._expr_checker,
            self._block_openers,
            self._block_closers,
        )
        # 后置注入：ExpressionChecker 的 pratt 原子回调复用共享 matcher 的
        # production 驱动原子匹配（参考 parser atomic_rules 流程，不手写原子逻辑）
        self._expr_checker.set_atom_matcher(self._matcher)

        self._discovery = Discovery(
            self._tree,
            self._block_openers,
            self._block_closers,
            self._all_bracket_openers,
            self._all_bracket_closers,
            matcher=self._matcher,
            trace=trace_discovery,
        )

        self.enable_phase0 = enable_phase0
        self.enable_phase1 = enable_phase1
        self.enable_phase2 = enable_phase2
    # ── 动态 block delimiter 收集 ─────────────────

    @staticmethod
    def _build_block_delimiters(
        rules: dict,
    ) -> tuple[set[str], set[str], dict[str, set[str]]]:
        """从语法规则的 bound 字段收集起止符集合及配对映射。

        Returns: (openers, closers, closer_to_openers)

            closer_to_openers — 每个 closer token 对应的有效 opener token 集合。
        """
        openers: set[str] = set()
        closers: set[str] = set()
        closer_to_openers: dict[str, set[str]] = {}
        for rule in rules.values():
            if not isinstance(rule, GrammarRule):
                continue
            bs = getattr(rule, "block_start", "") or ""
            be = getattr(rule, "block_end", "") or ""
            if not bs and not be:
                continue
            if bs:
                openers.add(bs)
            if be:
                closers.add(be)
            if bs and be:
                closer_to_openers.setdefault(be, set()).add(bs)

        return openers, closers, closer_to_openers

    def scan(
        self,
        source: str,
        *,
        predefined: dict[str, str] | None = None,
        undefine: set[str] | None = None,
    ) -> list[LintDiagnostic]:
        """扫源文本产出诊断。

        ⚠ **返回值只含用户诊断**。另有一路**内部 warning 旁路**（候选未收敛位点，
        """
        errors: list = []
        try:
            macro_defs, func_macros, _, _, _, clean_source, _ = scan_directives(
                source, self._rules_dir, predefined=predefined, undefine=undefine
            )
        except ConfigError as exc:
            # 指令处理器 fail-fast（如未闭合 `#define` 形参表）转**受控诊断**：
            # lint API 的用户（CLI/编辑器）不该收到 traceback（同下方 lexer 防御
            # 的姿态；报文点名原因、blocking ⇒ 退出码 1）。
            return [
                LintDiagnostic(
                    range=(Position(0, 0), Position(0, 0)),
                    message=f"preprocessor: {exc}",
                    severity=1,
                    code="preprocessor-error",
                )
            ]
        if macro_defs:
            # 宏体文本铺进流（与 pipeline 的 lint 输入、analyzer 的
            # `_expand_source` 同一条路）：语法是否成立由语法自己判。token 替身形态
            # 会让值体宏退化成“相邻原子”——如 `input NAME `M`（body `= 1'b1`）变
            # `input NAME tpc_marker_N` 两个相邻 id → ice40 语料实测 34 条
            # `phase-statement` 误报（曾经靠 `[macro_shape] suffix_leads` 形态特判
            # 绕开，形态特判与声明均已删）。
            lex_source, _, _, _ = expand_tokens(
                clean_source,
                macro_defs,
                rules_dir=self._rules_dir,
                prefix=self._macro_prefix,
                func_macros=func_macros,
            )
        elif clean_source != source:
            lex_source = clean_source
        else:
            lex_source = source

        try:
            tokens = self.lexer.tokenize(lex_source)
        except Exception as exc:  # noqa: BLE001 — lexer 无法处理输入时转诊断而非崩溃冒泡
            # 通用防御：lexer 无法处理输入（不支持的字符/行尾风格/BOM 等）时
            # 转诊断而非崩溃冒泡——否则调用方（CLI/编辑器集成）直接异常。
            # 不硬编码具体格式（CRLF/BOM 等由 lexer 侧支持），此处只对
            # "lexer 异常"这一通用情况做响应；lexer 修复后输入自然正常解析。
            return [
                LintDiagnostic(
                    range=(Position(0, 0), Position(0, 0)),
                    message=f"lexer error: {exc}",
                    severity=1,
                    code="lexer-error",
                )
            ]
        if not tokens:
            return errors

        # match_atom 位置级 memo 按 token 流隔离：scan 可能被复用（同一
        # scanner 实例扫多文件），新 token 流必须清空，避免跨文件位置串命中。
        self._matcher.reset_atom_memo()

        registry = CheckerRegistry()

        # ── P1: 块边界配对 ──────────────────────
        if self.enable_phase1:
            registry.add(
                BoundaryChecker(
                    0,
                    len(tokens),
                    self._block_openers,
                    self._block_closers,
                    self._block_pairs,
                    opener_prev_exclude=_derive_opener_prev_excludes(
                        self._tree, self._discovery._shape.clause_separators
                    ),
                )
            )

        # ── P0: 非法 token 检查 ─────────────────
        if self.enable_phase0:
            registry.add(MacroTokenChecker(0, len(tokens)))
            # 宏/指令卫生（MH 族）：扫**原始源码**（指令行已从 token 流剥离）
            if _macro_hygiene_cfg.get("enabled", True):
                prefix, _ = _load_config(self._rules_dir)
                registry.add(
                    MacroHygieneChecker(source, prefix, _macro_hygiene_cfg)
                )
            # 排版卫生（ST 族）：扫**原始源码行**（排版事实在字符层，
            # token 化不提供尾随空白/行长信息）
            if _style_check_cfg.get("enabled", False):
                if "max_line_width" in _style_check_cfg:
                    raise ConfigError(
                        "[linter] style_check.max_line_width 已迁移到 "
                        "[renderer].style.line_width（单一源，与折行阈值共读）"
                    )
                try:
                    _style = ConfigRegistry.get("renderer.style")
                    _line_width = int(_style["line_width"])
                except (KeyError, RuntimeError, TypeError, ValueError) as exc:
                    raise ConfigError(
                        "[linter] style_check 需要语言包声明 "
                        "[renderer].style.line_width（ST003 行宽单一源）"
                    ) from exc
                _style_cfg = dict(_style_check_cfg)
                _style_cfg["max_line_width"] = _line_width
                registry.add(StyleChecker(source, _style_cfg))

        # ── P2: 语句发现 + 扁平检查 ─────────────
        # discovery 产出多层级树（children 嵌套）；深度优先遍历把每个节点
        # 注册为独立 StatementChecker——父节点按 production 匹配（@Stmt 由
        # matcher 用 end_case 扁平跳过），子节点独立检查自身区间，扁平验证。
        if self.enable_phase2:
            _register_discovery_checkers(self, tokens, registry)

        # 未识别语句诊断（发现阶段记录）与各 Checker 诊断合并输出。
        # 宏定义的**形式化语法**约束在此层（AST 前）：指令行已被扫指令消费、不进 lint
        # 流，故必须对**原始源码**检查；语言包未声明 `[macro_syntax]` ⇒ 空（语言无关）。
        errors = macro_syntax_diagnostics(source, self._rules_dir)
        # 未识别语句位点（结构层只给中立记录，linter 转诊断）
        if self.enable_phase2:
            for site in self._discovery.unrecognized_sites():
                token = tokens[site.start]
                hint = self._token_hints.get(token.content)
                if hint:
                    # 语言包声明过的「超出范围构造」：点名换码，不再泛化
                    # （语言数据在 grammar，引擎只查表）。
                    errors.append(
                        LintDiagnostic(
                            range=token_span(token),
                            message=(
                                f"`{token.content}` 是 SystemVerilog 构造，"
                                f"超出本包范围（IEEE 1364-2005）：{hint}"
                            ),
                            severity=1,
                            code="unsupported-sv-construct",
                        )
                    )
                    continue
                errors.append(
                    LintDiagnostic(
                        range=token_span(tokens[site.start]),
                        message=site.message,
                        severity=1,
                        code="phase-unrecognized",
                    )
                )
        errors += registry.validate_all(tokens)
        # 内的两类**结构类**码；其余码（phase1-boundary / lexer-error / 宏卫生 / ST*）
        # 一律保留 ⇒ 真错不被静默。
        return errors

