# Gap — 跨包重复实现（同一能力两套可执行载体、互不通用）

- 状态：**未闭环**（2026-11-27 审查：6 项真重复 + 4 项半重复）；处置：**D1 → 0.1.5 块 10**
  （用户可见缺陷，判据见 D1「方向」），**D2–D10 → 0.1.6 架构轴**（排期顺序见
  `ROADMAP.md`「跨包重复收敛」）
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

**结论级别 `partial`**：D1/D2/D4/D5b/D6 有自有复现，其余为代码/配置面确证或评审探针（未跑全量）。
本轮**未**覆盖：c4/yaml 与两主包的重复（仅作参照）、性能面、第三方生态输入。

## 台账（T4：2026-11-27）

| # | 能力 | C 侧载体 | Verilog 侧载体 | 性质 | 等级 |
|---|---|---|---|---|---|
| D1 | 检查规则激活/元数据 | 规则表驱动（`[[checks]]` + active ids） | 一半 postpass 硬编码 code/message/level | 真重复（协议） | 高·复现 |
| D2 | 语言样式/页宽 | renderer `[style]` 单套 | renderer `[style]` + `[formatter.style]` + linter `[style_check]` | 真重复（声明面） | 高 |
| D3 | 整型常量表达式求值 | 引擎 `[condition]` + `condition.py` | 包内 3 套 Python 求值器 | 真重复（算法） | 高 |
| D4 | 数字分隔符 | `[[number.based]].digit_separator` 声明 | 引擎硬编码 `_` 转移 | 真重复 + 语言知识进引擎 | 高 |
| D5 | 格式化的注释/指令拼写与输入契约 | renderer 声明驱动（`comment_syntax`） | formatter 硬编码 8+ 处；ifdef 家族生产不可达 | 真重复（两套输入契约） | 高·复现（D5b） |
| D6 | 空体宏调用往返 | 无策略（默认 splice） | `macro_policy` Python 策略 | 单套实现·不可复用 | 高·复现 |
| D7 | 符号声明 | `c_symbol_collect` + parser `register` | 引擎 `symbol_declare`（scope 推断） | 半重复（两套词汇） | 中 |
| D8 | 解析期作用域声明 | parser `scope` + analyzer `scope` 手抄 | `[X.parser.peek] scope="analyzer"` 单源 | 半重复（两套拼写） | 中 |
| D9 | linter 检查挂载 | 顶层 `[macro_syntax]`（无条件调用） | `[linter]` 键（scanner 硬编码注册） | 半重复（两套协议） | 中 |
| D10 | 跨文件单元/定义索引 | 图只有 include 边、无定义索引 | `module_index` → 图 definitions + 检查直读 | 半重复（一个能力三条消费路径） | 中·探针 |

## 真重复（D1–D6）

### D1. 检查规则激活/元数据面（用户可见）
- **两套**：C 的 postpass 从规则记录取 message/severity（`grammar/c/plugins/checks/labels/rules/_label_check.py:67`、
  `.../macro_args/rules/_macro_args_check.py:75`）；Verilog 的 CC001/LC001/UN001/W101–W202 直接硬编码
  （`.../checks/case_check/_case_check.py:37`、`.../latch_check/_latch_check.py:106`、`.../width_check/_width_check.py:98`），
  **不在任何 `[[checks]]` 表**；AW001 半规则化但消息已与 `.../always_check/rules/always.toml:17` 漂移。
- **复现**：`ProjectChecker(rules_dir=…, enabled_rules=[]).check(…)` ⇒ C 的 `LAB001` 消失、V 的 `CC001/LC001` 照报。
  连带：用户 config `enabled=["CC001"]` 会因规则表无此 id 而 fail-fast（unknown id）。
- **互不通用**：引擎只导出 `active_rule_ids`（`analyzer/checks.py:50`），无"激活规则记录"面；V 想可配只能逐处重写。
- **方向**：引擎补 `active_rule_records()`，V postpass 统一从记录取 message/severity；判据 = 上述复现变静默且 diag 基线码集合不变。排期 = 0.1.5 块 10（`PROGRESS.md`）。

### D2. 语言样式/页宽声明
- Verilog 三处：renderer `indent=4/max_inline=40`（`grammar/verilog/base/_style.toml:5`）→`renderer/loader.py:78`；
  formatter `indent_width=4/max_line_width=100`（`grammar/verilog/plugins/formatter/tpc.toml:62`）→`formatter/style.py:15`；
  linter `max_line_width=100`（`grammar/verilog/base/_style_check.toml:15`，注释自认"改一处须同步"）。C 只有 renderer 一套。
- **互不通用**：键名与语义不同（`max_inline` = Doc IR 预算 vs `max_line_width` = 折行阈值，40 vs 100）；
  `tpc format` 宽度实际由 formatter 决定，renderer 那份只影响非 format 路径。
- **方向**：单一 style 源（formatter 读 `renderer.style`，或合并为一个声明面）；判据 = 临时包 `indent=2` 时 format 与非 format 同为 2。

### D3. 整型常量表达式求值
- 引擎：`preprocessor/condition.py` 声明驱动（算子/优先级/字面量由 `[condition]` 给），目前只接 C 的 `#if`。
- Verilog 包内三套：`grammar/verilog/plugins/checks/_shared.py:196`（`_ExprParser`/`const_eval`，供 case/latch/width）、
  `.../elaboration/_elaborator.py:535`（generate 条件）、`.../checks/width_check/_width_check.py:161`
  （`_ChainedConstParser`，注释自认"与 `_ConstExprParser` 差别只在叶子形态"；结构重复处置 B-C4）。
- **互不通用**：引擎那份绑宏展开/`defined` 上下文；包内三份把文法/优先级写死、只吃 params，无共享入口。
- **方向**：抽引擎"整型常量表达式求值"原语（声明算子/字面量 + 符号解析回调），C 的 `[condition]` 与 V 的算子声明同形，checks/elaboration 共用。

### D4. 数字分隔符（同时是语言知识进引擎）
- 引擎无条件给数字状态挂 `underscore` 转移（`lexer/number_gen.py:261-431`、`lexer/number_runner.py:79`）；
  C23 的 `'` 走声明 `digit_separator`（`lexer/number_gen.py:475`、`grammar/c/plugins/c23/_number_c23.toml:25`）。
- **互不通用且互斥**：把 `_` 写成 `digit_separator` 会与硬编码转移撞键报 `ConfigError`（`number_gen.py:224`）。
- **方向**：删硬编码，Verilog 声明 `digit_separator="_"`（多分隔符则扩成字符集）；判据 = 声明不撞键且 `1_000` 仍单 token。

### D5. formatter 的注释/指令拼写与输入契约
- **(a) 拼写**：formatter 硬编码 `//`、`/* */`、`` `ifdef`` 共 8+ 处（`.../formatter/boundary.py:812`、`passes/column_align.py:115`、
  `passes/wrap.py:100`、`passes/inst_port.py:150`、`passes/ifdef.py:15`、`passes/indent.py:19` 等）；引擎唯一来源是
  声明驱动的 `lexer/comment_syntax.py`，同插件 `boundary.py:422` 又按 token 协议推导——内部自相矛盾。
- **(b) 输入契约**：`tpc format` 顺序是 format → 指令行回插 → 注释/条件块还原（`pipeline/__init__.py:1028`），
  formatter 收到的是 marker 注释文本。2026-11-27 spy 实测：生产管线里 `passes/ifdef.py:63` 收到 **0 条指令行**，
  直调 `format_source(raw)`（仓内仅测试调用）收到 **3 条** ⇒ ifdef 家族在生产路径不可达，两套输入契约。
- **定性**：世界 A/B 本身已接受（`renderer/renderer_architecture.md`「世界 A/B 原语不互通」），但代价落成了"两套拼写 + 两套输入契约"。
- **方向**：formatter 接 `comment_syntax`/token 协议；明确 `format_source` 与管线入口只留一个契约，或加"ifdef pass 收到 ≥1 指令行"门禁。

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
  （`grammar/c/01_declarations.toml:51` 的 3 条 vs `:78` 的 1 条）。
- **方向**：引擎 symbol 原语加 site/多路径/历史/不报 E001 策略，C 回同一原语；否则至少加两处一致性门禁。

### D8. 解析期作用域声明两套拼写
- Verilog 用 `[X.parser.peek] scope="analyzer"` 单源（`grammar/verilog/01_module/00_base.toml:40`、`.../50_func_task.toml:41`，共 4 条）；
  C 手抄 parser+analyzer 两处（`grammar/c/03_statements.toml:33` vs `:41`、`:123` vs `:136`）。
- 评审探针：去掉全部 scope 帧后 V 的 AST 逐字节不变（peek 无运行期承重）、C 解析失败 ⇒ `peek` 是否该保留待复核
  （T3 台账 `gap-engine-abstraction-audit.md` #3 行"Verilog 走 peek + typed_ports"表述需修正）。

### D9. linter 检查挂载两套协议
- Verilog：`[linter].macro_hygiene/style_check`，`linter/scanner.py:54-66` 硬编码 `declare_cfg` + `:380` 注册，对应能力 `linter.rules`；
- C：顶层 `[macro_syntax]`，`linter/scanner.py:400` 无条件调用，读取点 `preprocessor/macro_shape.py:148`。
- `core/engine_capabilities.py:64` 只把 `[linter]` 映射成 `linter.rules`；C 的 `[engine].uses` 不含 linter.rules 却实际用了 lint 检查
  ⇒ 语言包可绕过能力声明启用 lint；`plugin_loader` 不收 linter 段，第二门语言加自有 lint 检查只能改引擎。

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
- parser/linter：无语言字面量分支；statement discovery 单实现 + `[discovery]` 声明面；lookahead 两门语言都用；
  `macro_syntax`（宏定义形式）与 `macro_hygiene`（指令卫生）是不同检查，非两套同能力。
- 符号模型：C 直接 import 引擎 `Scope/Symbol`；postpass 契约（run/produces/requires/ast_optional）两包同构、同一 loader 校验。
- 图边面：`kind + from` 统一，C include / V instantiation 同图同 API。
- renderer layout schema 单一，C 未被逼用 Verilog 键；宏/条件块还原是引擎单份（`comment_restore` 与 formatter ifdef 不是同一能力）。

## 关联档待复核

- `gap-language-pack-scope.md`「已知偏差 #5 include 内容未进流」与 `gap-c-preprocessor-scope.md` ⑱
  「include 机制真实」冲突（2026-11-27 实测：内容在流里，渲染期"剪枝不完整 ⇒ 整文件原文输出"
  退化为保真问题，非未包含）——待二档择一修正，本档不复制结论。
- 已同步（2026-11-27，只落目标档）：T3 台账事项（#3 peek/typed_ports、#13 units 表述）已写入
  `gap-engine-abstraction-audit.md`，D4 已写入 `gap-language-penetration.md`；本档不再复述修正文本。

## 关联条目

- 审查工具/证据：`tools/lang_penetration.py`、`tools/min_pack_probe.py`、`tools/structural_score.py`、`tools/feature_sites.py`
- 复现入口：D1/D6 见本文命令；D5b 见 `grammar/verilog/plugins/formatter/passes/ifdef.py` 的 spy 探针（临时脚本，未入库）
- 机制文档：`renderer/renderer_architecture.md`（世界 A/B 接受面）、`core/engine_capabilities.py`（能力面）、
  `core/check_registry.py` + `analyzer/checks.py`（检查规则框架）、`core/component_protocol.md`（能力插件契约）
- 排期：D1 = 0.1.5 块 10（`PROGRESS.md`）；D2–D10 = 0.1.6（`ROADMAP.md`「跨包重复收敛」）。
