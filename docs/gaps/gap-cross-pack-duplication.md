# Gap — 跨包重复实现（同一能力两套可执行载体、互不通用）

- 状态：**部分收敛**（D9 已收敛：linter 检查族挂载协议统一；D2 已收敛：两处死配置 +
  indent/line_width 单一源；D8 已收敛：C 改用 peek；剩余 = D3、D5–D7、D10；**→ 0.1.6 架构轴**，
  排期顺序见 `ROADMAP.md`「跨包重复收敛」）
- 关联：`gap-engine-abstraction-audit.md`（T3 台账——本档补「跨包重复实现」轴）；`gap-language-penetration.md`（相邻：引擎持语言语义）；`gap-feature-scatter.md`（P-A 同一事实多处登记）
- 参照：—

## 边界是什么（判据）

**判据（作者 2026-11-27 定义）**：同一能力本应一种抽象，实际按语言各写一套、且互不通用。
与相邻档分工：`gap-language-penetration.md` 问"引擎里有没有某语言语义"；`gap-feature-scatter.md`
问"同一事实要手工登记几处"；本档问"**同一能力有几套可执行载体，换语言能不能复用**"。

**收录判据**（三条同时成立）：
1. 同一能力有 ≥2 套**可执行载体**（Python 实现 / 声明面 / 输入契约），不是纯配置键差异；
2. 互不通用：改一门语言不动另一门；第三门语言只能二选一或抄写；
3. 有可证伪证据（最小复现命令或探针）；只有代码阅读的记「观察，未复现」。

**结论级别 `partial`**：D5b/D6 有自有复现，其余为代码/配置面确证或评审探针（未跑全量）。
本轮**未**覆盖：c4/yaml 与两主包的重复（仅作参照）、性能面、第三方生态输入。

## 台账（T4：2026-11-27）

| # | 能力 | C 侧载体 | Verilog 侧载体 | 性质 | 等级 |
|---|---|---|---|---|---|
| D2 | 语言样式/页宽 | renderer `[style]` 单套 | renderer `[style]`（indent / line_width / max_inline）；formatter 与 ST003 共读 line_width | **已收敛**（两处死配置修复；indent/line_width 单一源；max_inline 独立） | — |
| D3 | 整型常量表达式求值 | 引擎 `[condition]` + `condition.py` | 包内 3 套 Python 求值器 | 真重复（算法） | 高 |
| D5 | 格式化的注释/指令拼写与输入契约 | renderer 声明驱动（`comment_syntax`） | **D5a 已收敛**（17 处 → `syntax.py` 单源）；D5b ifdef 家族生产不可达 | 真重复（两套输入契约，剩 D5b） | 高·复现（D5b） |
| D6 | 空体宏调用往返 | 无策略（默认 splice） | `macro_policy` Python 策略 | 单套实现·不可复用 | 高·复现 |
| D7 | 符号声明 | `c_symbol_collect` + parser `register`（**取名路径已对齐 + 门禁**，2026-12-10） | 引擎 `symbol_declare`（scope 推断） | 半重复（路径漂移已收敛，剩"自建语义 API vs 引擎原语"） | 中（残余触发式） |
| D8 | 解析期作用域声明 | `peek = { scope = "analyzer" }`（2026-12-09 起） | `[X.parser.peek] scope="analyzer"` 单源 | **已收敛**（C 改用 peek；parser 侧 scope 手抄删除） | — |
| D9 | linter 检查挂载 | `[linter] macro_syntax`（2026-12-08 起） | `[linter]` 键（macro_hygiene/style_check） | **已收敛**（挂载协议统一：`[linter]` 检查族 → `linter.<检查名>`，能力面 `linter.rules`） | — |
| D10 | 跨文件单元/定义索引 | 图只有 include 边、无定义索引 | `module_index` → 图 definitions + 检查直读 | 半重复（一个能力三条消费路径） | 中·探针 |

## 真重复（D3、D5(b)–D6；D2/D5(a)/D8/D9 已收敛）

### D2. 语言样式/页宽声明（**已收敛，2026-12-08**）
- 现状：`[renderer].style` 是布局事实的**唯一来源**：`indent`（缩进）、`max_inline`
  （Doc IR 行内预算）、`line_width`（硬行宽）。formatter 与 linter ST003 共读
  `renderer.style.line_width`；`[formatter.style]` 整段删除。
- **两处死配置已修**（同一形状：读父表键）：
  - `[formatter.style]`：`formatter/style.py` 按表键 `formatter.style` 读，内联表被展平
    成点键 ⇒ `KeyError` → 永远取默认 4/100；
  - `[formatter.wrap]`：`passes/wrap.py::_load_wrap_config` 同样读父表 ⇒ 惩罚参数从未生效。
  两段声明值都恰好=代码默认，故长期未暴露。修法 = 逐点键读取。
- **已定性**：`max_inline`（40，Doc IR 预算）与 `line_width`（100，硬折行）**不是同一真相**，
  不合并；`indent` 与 `indent_width` 是同一真相 ⇒ 单一源。
- 判据：临时包 `indent=2` + `line_width=60` ⇒ `format` 缩进 2、按 60 折行，且同包 ST003
  也在 60（`tests/languages/verilog/test_formatter_config.py::test_style_single_source_drives_format`；
  旧实现红：`assert 100 == 60` / 早前 `assert 4 == 2`）。
- **类门禁**：`tests/policy/test_config_declaration_consumers.py` 对每个内置包断言"代码读取的
  字面量键不得是被展平父表"（改前红 `formatter.wrap`，改后绿）。

### D3. 整型常量表达式求值
- 引擎：`preprocessor/condition.py` 声明驱动（算子/优先级/字面量由 `[condition]` 给），目前只接 C 的 `#if`。
- Verilog 包内三套：`grammar/verilog/plugins/checks/_shared.py:196`（`_ExprParser`/`const_eval`，供 case/latch/width）、
  `.../elaboration/_elaborator.py:535`（generate 条件）、`.../checks/width_check/_width_check.py:161`
  （`_ChainedConstParser`，注释自认"与 `_ConstExprParser` 差别只在叶子形态"；结构重复处置 B-C4）。
- **互不通用**：引擎那份绑宏展开/`defined` 上下文；包内三份把文法/优先级写死、只吃 params，无共享入口。
- **方向**：抽引擎"整型常量表达式求值"原语（声明算子/字面量 + 符号解析回调），C 的 `[condition]` 与 V 的算子声明同形，checks/elaboration 共用。

### D5. formatter 的注释/指令拼写与输入契约
- **(a) 拼写（已收敛，2026-12-09）**：原状 = formatter 硬编码 `//`、`/* */`、`` `ifdef`` 共 17 处
  （`boundary.py` 2 处、`column_align.py` 6 处、`wrap.py`/`wrap_comments.py`/`inst_port.py`/
  `ifdef.py`/`indent.py`/`ifdef_annotate.py`），而语言包已在 `[comment].pairs` 与
  `[macro_recognition]` 声明同一批事实（引擎唯一读取点 = `lexer/comment_syntax.py` /
  `preprocessor/macro_shape.py`），同插件 `boundary.py` 又按 token 协议推导——内部自相矛盾。
  收敛 = 新增 `formatter/syntax.py::TextStyle`（唯一读取点）+ 能力键 `build_text_style`；
  `format_source` / 管线 `format_generated` 按 `rules_dir` 注入，8 个 pass + 扫描器消费。
  条件编译的**语义分组**留在 formatter（`directive` 只声明"哪些名字是指令"，无分组），
  **前缀仍取声明**。判据（改前红）：临时包加行注释 `##` ⇒ `wrap_comments` 按 `## ` 折行；
  临时包前缀换 `$` ⇒ `$ifdef` 是指令行、反引号行不是；静态门禁 formatter 不得写声明过的
  文本字面量（改前 47 处/8 文件红）。
  **未做（触发式）**：把条件分组也声明化（`[macro_recognition] conditional = [...]`）——
  `directive` 只声明"哪些名字是指令"，加分组键会让声明面多一层；触发 = 第二门语言需要
  formatter，或分组与声明漂移的真实现象出现。
- **(b) 输入契约**：`tpc format` 顺序是 format → 指令行回插 → 注释/条件块还原（`pipeline/__init__.py` 的
  `_prepare_render_output`），formatter 收到的是 marker 注释文本。**2026-12-10 探针复测**（spy
  `pipeline.format_generated` 的入参）：

  ```text
  // <tpc:directive:0>
  module m ();

      // <tpc:cond:0>
      wire [WIDTH - 1:0] b;
      // <tpc:cond:1>
  endmodule
  ```

  生产入参 **0 条指令行**（`` `` 开头行），条件块被 marker 包住；还原后输出里未选中的分支
  （`ifdef` 分支）逐字保留、选中分支（`else`）被格式化 ⇒ **同一 ifdef 的两个分支一边格式化、
  一边原文**（示例输出：`a` 保留 2 空格 + `WIDTH-1:0`，`b` 变 4 空格 + `WIDTH - 1:0`）。
  直调 `format_source(raw)` 同源输入则收到 **4 条指令行**（define/ifdef/else/endif），两分支
  同规则格式化。⇒ ifdef 家族只在直调入口可达。
  消费者面：`format_source` 仓内**无生产线调用**（`tpc format` 走 `run_pipeline_on_source` →
  `format_generated`；直调者只有 `tests/fuzz`/`tests/edge`/语言包测试），其 docstring 里
  "供 VS Code 插件 / CLI 使用"的 CLI 半句已失实。
- **定性**：世界 A/B 本身已接受（`renderer/renderer_architecture.md`「世界 A/B 原语不互通」），但代价落成了"两套拼写 + 两套输入契约"；
  拼写面已收敛（(a)），输入契约面仍两套（(b)）。
- **方向**：剩余 = 明确 `format_source` 与管线入口只留一个契约，或加"ifdef pass 收到 ≥1 指令行"门禁（(b) 待决策）。

### D6. 空体宏调用往返
- 唯一实现是 Verilog `grammar/verilog/plugins/macro_policy/_policy.py:22`（能力入口，按 rules_dir 隔离）；C 无该能力 → 默认 splice。
- **复现**：`run_pipeline_on_source("#define LOG(x)\nint main(void){LOG(1);return 0;}\n", rules_dir="grammar/c")`
  ⇒ 输出 `;`（宏调用消失）；Verilog `` `define KEEP `` + `` `KEEP reg [3:0] q; `` 保留原文。
- **性质**：一套实现 + 另一门语言没有；因策略是**每语言一个 Python 回调**，C 无法复用、只能再写一份。
- **方向**：把"空体宏处置"变成声明面（mode + 空体判据），或引擎默认保原文。

## 半重复（D7–D10）

### D7. 符号声明两套词汇
- 引擎 `analyzer/primitives/_symbol.py:75`（`symbol_declare`；scope 带 `name_attr` 时推断 symbol，L31-46 注释明示"避免重复写两份"），Verilog 用；
  C 自建 `grammar/c/plugins/semantics/_api.py:149`（不报 E001、保留声明历史）+ parser `register`（`grammar/c/03_statements.toml:124`）。
- C 同一符号在 parser/analyzer **各写一次**，键名不同（`name_paths` vs `name_path`），路径列表已不一致
  （`grammar/c/01_declarations.toml:51` 的 3 条 vs `:78` 的 1 条；`:493` 的 4 条 vs `:507` 的 2 条）。
- **复现（2026-12-10 探针：parser 注册 vs `c_symbols` 产物）**：口径同
  `tests/languages/c/conftest.py`（parse → `AnalysisTraversal(rules).analyze` →
  `_api.product_from`），临时给 `parser.parser_core._ScopeStack.register` 加记录：

  | 源码 | parser 注册 | analyzer 产物 |
  |---|---|---|
  | `typedef int (*fp)(int);` | `fp:typedef` | **空** |
  | `int (*handler)(int);` | `handler:function` | **空** |
  | `int (*(*f)(int))(char);` | `f:function` | **空** |
  | `void g(int (*cb)(int)) {}` | `cb:variable` | **缺 cb** |
  | `typedef unsigned long ulong;` / `void h(int x) {}` | 一致 | 一致 |

  ⇒ 两处路径表已漂移，analyzer 侧**漏收**函数指针声明符（parser 的 `.inner.` 两条变体没抄过去）；
  `FuncDef` 两边一致（各 2 条）。
- **现状消费面**：`c_symbols` / `declaration_view` 目前只被 C 包测试读，**没有生产检查消费**
  ⇒ 今天无用户可见误诊，但"两套路径必然再漂"的结构成立。
- **2026-12-10 收口（作者选 A）**：analyzer 两个站点的 `name_path` 补齐为与 parser
  `register` 同一列表（`Declaration` 3 条、`ParamDecl` 4 条），并修正
  `collect_declarator_site` 的 kind 判定序（**typedef 先于函数标记**：`typedef int (*fp)(int);`
  曾被归成 `function`，与解析期条目序相反）。门禁
  `tests/languages/c/test_c_symbol_name_paths.py`（同规则两处路径集一致 + 4 个嵌套声明符
  形态产物断言；改前红：门禁报 Declaration/ParamDecl 两处不一致、4 个形态全缺）。判据：
  C **1238 passed**；`tests/engine/analyzer` **394 passed**；C 进程内 A/B **0/14**；
  pyright 变更文件 0 errors。
- **残余（触发式，未做）**：C 自建 `semantics/_api.py` + parser `register` 仍是两套实现
  （对照引擎 `symbol_declare`）——彻底单源要 B 方向（仿 `peek` 的跨段引用）；触发 = 第三门
  语言也要符号收集，或再出现第二处"两处路径"漂移。现状 `c_symbols` 无生产检查消费，
  故本轮无用户可见变化。

### D8. 解析期作用域声明两套拼写（**已收敛，2026-12-09**）
- 原状：V 用 `[X.parser.peek] scope="analyzer"` 单源（4 条）；C 手抄 parser+analyzer 两处
  （`grammar/c/03_statements.toml:33` vs `:41`、`:123` vs `:136`）。
- 收敛：C 的 `[CompoundStmt.parser]` / `[FuncDef.parser]` 改为
  `peek = { scope = "analyzer" }`，删除 parser 侧 `scope` 手抄；两包 parser 作用域帧
  都从 analyzer 单源拷贝（`core/define.py::_resolve_peek`）。
- 判据：`tests/languages/c + tests/engine/parser` **1460 passed**；C A/B **0/14**
  （帧值不变）。残留观察：V 的 peek 无 AST 承重（parser scope 未被消费），同机制保留，
  不再算两套拼写；删引擎 peek 支持会动 schema/测试/baseline，另立触发。

### D9. linter 检查挂载两套协议（**已收敛，2026-12-08**）
- 原状：Verilog 走 `[linter]` 段（`macro_hygiene/style_check` → `linter.<检查名>`），
  C 的 `[macro_syntax]` 却经 `[preprocessor] macro_config` 读取 ⇒ 两套挂载协议；
  `core/engine_capabilities.py` 只把 `[linter]` 映射成 `linter.rules` ⇒ C 实际运行 linter
  检查却不声明该能力（能力门禁看不见）。
- 收敛：声明迁到 `[linter] macro_syntax = { file, section }`，`linter/macro_syntax.py` 按
  `linter.macro_syntax` 读参数（`preprocessor/macro_shape.py` 不再持有该面）；C 补
  `linter.rules.v1`。能力推导与既有门禁**自动**看见该检查，无需新机制。
- 判据：同包副本删 `[linter]` 段（宏配置里的 `[macro_syntax]` 仍在）⇒ 不启用
  （`tests/engine/linter/test_macro_syntax_checks.py::test_check_family_is_mounted_under_linter_section`）；
  能力门禁改前红（C 缺 `linter.rules`）→ 改后绿。
- 残余边界（接受，非重复）：**检查实现**仍在引擎侧（`macro_hygiene`/`style_check`/
  `macro_syntax` 的 checker 是引擎代码）；语言包只能声明参数、不能提供自有 raw-source 检查。
  触发 = 第二门语言需要自己的 linter 检查族时，把检查实现做成组件能力（与 `[analyzer] handlers` 同级）。

### D10. 跨文件单元/定义索引（边面已统一，定义面未统一）
- 图已建但只从报告出口返回（`analyzer/checker.py:144/164`），postpass 仍拿裸 `module_index`（`:254`）；
  精化插件另走服务面（`analyzer/elaboration/service.py:117`）；`unit_graph.definitions` 只由 V 的 `module_index` 供
  （`analyzer/unit_graph.py:264`）；V 检查直读 `module_index`+AST 绕过图（`.../hier_check/_hier_check.py:141`）。
- C 实测：图只有 include 边、`definitions={}`、`c_symbols` 不聚合 ⇒ 同一"定义索引"能力三条消费路径，C 侧没有。
- **边界**：边面统一成立（ADR-0027）；残余未闭环项 = 图/服务面不进 postpass、定义索引只服务 Verilog。

## 其余观察（未复现，不单独立项）

- **点路径/取名原语**两份：引擎 `analyzer/primitives/_symbol.py:168` vs C `grammar/c/plugins/semantics/_api.py:80`（先例 `marker_matches` 已上提）。
- **注释/字符串跨度**实为 4 套：`lexer/capture_runner.py:446`、`preprocessor/_expand.py:170`、`preprocessor/macro_expand.py:65`、
  `preprocessor/macro_expand.py:610`——`gap-comment-string-span-consistency.md` 只记 2 套，块 5"跨度单一来源"的闭环方案不覆盖后两套。
- **C 默认管线 transform 空跑**：无 `[[pipeline.units]]` ⇒ transform 无插件/槽位（trace 实测 produced=None）；c4 显式声明 units 并注释
  "本语言下 slots/map/codegen 都是空跑"（`grammar/c4/tpc.toml:36`）⇒ abstract 空转；T3 台账 #13"units 仅 Verilog"已过时。

## 已确认统一（本轮排除项）

- 词法/预处理：hideset 宏展开单算法；`ifdef` 与 `#if` 共用同一条件块机制；注释/数字/字符串/宏形态全声明驱动；include 与行映射单路径。
- linter 检查挂载：`[linter]` 段单一协议（`linter.<检查名>`；`macro_syntax` 与
  `macro_hygiene`/`style_check` 同形）——D9 收敛于 2026-12-08。
- parser/linter：无语言字面量分支；statement discovery 单实现 + `[discovery]` 声明面；lookahead 两门语言都用；
  `macro_syntax`（宏定义形式）与 `macro_hygiene`（指令卫生）是不同检查，非两套同能力。
- 符号模型：C 直接 import 引擎 `Scope/Symbol`；postpass 契约（run/produces/requires/ast_optional）两包同构、同一 loader 校验。
- 图边面：`kind + from` 统一，C include / V instantiation 同图同 API。
- renderer layout schema 单一，C 未被逼用 Verilog 键；宏/条件块还原是引擎单份（`comment_restore` 与 formatter ifdef 不是同一能力）。

## 关联档待复核

- 已同步（2026-11-27，只落目标档）：T3 台账事项（#3 peek/typed_ports、#13 units 表述）已写入
  `gap-engine-abstraction-audit.md`；本档不再复述修正文本。
- 2026-12-08 已同步：T3 #13 uses 计数（C 10 / V 16）、#2 双拼写计数（`*_alias.toml` 4 个）、
  渗透档快照（硬 13 / 弱 74）；`gap-language-pack-scope.md` #5 的 include 口径已与
  `gap-c-preprocessor-scope.md` ⑱ 对齐。

## 关联条目

- 审查工具/证据：`tools/lang_penetration.py`、`tools/min_pack_probe.py`、`tools/structural_score.py`、`tools/feature_sites.py`
- 复现入口：D6 见本文命令；D5b 见 `grammar/verilog/plugins/formatter/passes/ifdef.py` 的 spy 探针（临时脚本，未入库）
- 机制文档：`renderer/renderer_architecture.md`（世界 A/B 接受面）、`core/engine_capabilities.py`（能力面）、
  `core/check_registry.py` + `analyzer/checks.py`（检查规则框架）、`core/component_protocol.md`（能力插件契约）
- 排期：D3、D5–D8、D10 = 0.1.6（`ROADMAP.md`「跨包重复收敛」）。
