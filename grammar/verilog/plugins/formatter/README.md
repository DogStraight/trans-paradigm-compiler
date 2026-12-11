# formatter/ — 渲染世界 B：Verilog formatter 插件（文本行 pass 管线）

> 双世界：世界 B（本插件——renderer/ 世界 A 输出文本后的文本行 pass 管线）
> → 本文档；世界 A（Doc IR 声明式渲染，`renderer/`）→
> `renderer/renderer_architecture.md`（2026-09-04 由原 docs/renderer_architecture.md
> 双世界合版拆分，两文档互相指针）。
> 决策背景：改进路线（原 ADR-0006）已落地，2026-09-04 ADR 收敛删除，
> 决策历史 git log 可追溯。

## 一句话定位

Verilog formatter：**文本行 pass 管线**，操作裸 `list[str]` + 行上下文
（LineContext）。verilog 的 `format_source` 与管线 `format_output` 走这条路
（缩进/品类对齐/端口对齐/折行）。与世界 A 原语集与布局模型互不相通——世界 A
是 Doc IR 声明式，世界 B 是命令式行 pass（各有取舍：A 跨语言通用，B Verilog
高精度，Verible 参照）。

## 数据流

```
源文本
  → pre_scan_passes（能力面声明的前置文本遍：拆端口尾行 + 拆参数化实例化尾行）
  → TextStyle（文本层事实：注释标点 + 指令前缀/名字，见下节）
  → BoundaryScanner.scan（token 流 → 每行 LineContext）
  → FormatterEngine.run（按配置依次执行 pass）
    → indent（缩进重排，最前）
    → ifdef（条件编译块内容缩进）
    → category（品类对齐：port_dir/declaration/parameter/...）
    → inst_port（实例端口对齐）
    → wrap（宽度折行，最后）
  → 清理行尾尾随空格
```

## 引擎内建遍（阶段 4b）

- `PassKind` 枚举：indent/ifdef/align/wrap/comment/annotate/custom——pass
  从"自由 handler 函数"升格为"类型化内建遍"。
- `criterion` 量化拒绝准则：`min_group_size`/`max_span`/`max_width`，运行前
  检查、不满足跳过该遍（布局决策显式化，cmake-format 借鉴方向）。
- 实际接入：wrap 带 `max_width` 拒绝、品类对齐带 `min_group_size` 拒绝、
  wrap_comments 升格 COMMENT 遍（均默认关闭或纯优化）。

## Cell/Table 语义（2026-12-09，TODO §3.2）

行内单元格的边界判据（对齐遍与端口遍共用同一套，不再「逐 artifact 打补丁」）：

- **整列为空 ⇒ 不占位**：组内没有任何行填该列时，不出分隔空格（`assign` 与名字之间
  不再出现 3 个空格：`assign a = …`）。
- **name 列只在有 init 时补到最宽**：`assign a = …` / `assign long_name = …` 的 `=`
  同列；无 init 的行不补，`;` 前不留尾随空格。
- **实例端口只对齐 name 列**：`(` 同列，表达式是单元格内容、不填充
  （`)` 前不再留 pad：`.clk_i  (clk_i)`）。
- **空格用 `{ space = true }` 表达**（世界 A 原语）：转义标识符的终结空格之后不再
  叠一个（`module \my$mod (`）。

## 带结构行（阶段 3）

- 拆行 pass（inst_port/wrap）就地同步 contexts：拆出的每段派生复制源行 ctx，
  wrap 续行段标记 `multi_line_cont`——根治"拆行后行号漂移"。
- 引擎 run 后兜底对齐：漏同步的 pass 自动按就近行派生补齐。

## 文本层事实（syntax.py，2026-12-09 T4-D5a）

formatter 按行判断注释与指令，但**标点不在本插件里写**——语言包已经声明：

| 事实 | 声明面 | 引擎读取点 |
|------|--------|-----------|
| 注释标点 | `base/_lexer.toml` `[comment].pairs` | `lexer/comment_syntax.py` |
| 指令前缀 + 名字 | `base/_macro.toml` `[macro_recognition]` | `preprocessor/macro_shape.py` |

`syntax.py::TextStyle` 把两者归一成一个可注入对象（`line_starts` / `block_open` /
`block_close` / `directive_prefix` / `directive_names`）——`boundary.py` 与全部
pass 只消费它。注入面：`format_source` 与管线 `format_generated`（能力键
`build_text_style`）按实际 `rules_dir` 构造并显式传入；直调 pass/扫描器未传时取
本包声明（`default_text_style`，formatter 随包发布、只服务该包）。

**例外（语言侧语义，非声明事实）**：条件编译的**语义分组**（`ifdef/ifndef` 开、
`elsif`/`else` 中、`endif` 收）留在 `syntax.py` 的 `_CONDITIONAL_*` 词根——声明面
只给"哪些名字是指令"，没有分组；**前缀仍取声明**，换前缀的语言包不用改 formatter。

门禁：`tests/languages/verilog/test_formatter_text_sources.py`（formatter 代码不得
出现声明过的文本字面量；临时包改声明后行为必须跟随）。

## 两条入口的输入契约（D5b，2026-12-10）

| 入口 | 输入 | ifdef 家族 |
|------|------|-----------|
| `format_source(source, rules_dir)` | 原始 Verilog（可含 `` `define`` / `` `ifdef``） | 生效（全部 pass） |
| 管线 `format_generated`（`tpc format`） | 渲染产物：预处理构造已换成**整行 marker 注释**（`// <tpc:cond:N>` 等） | **不参与（设计上）** |

管线顺序 = keep_blank → **format** → 指令行回插 → 注释/条件块还原（`pipeline._prepare_render_output`）：
formatter 跑在还原之前，还原的原文逐字落回、不再过 formatter（2026-09-17 darkriscv 误解析回归）。
所以管线入参**没有指令行**——`ifdef`/`ifdef_annotate` 只服务原始文件入口。门禁：
`tests/languages/verilog/test_render_restore_boundary.py::test_production_formatter_input_has_no_directive_lines`
（输入侧）+ `test_condition_block_restored_text_verbatim`（输出侧）。

## 边界扫描（boundary.py）

token 流单次遍历 → 每行 LineContext：scope 栈/块头块尾/ifdef 分支/单语句头/
多行续行/端口列表结束/指令行。**结构 token 全部从语法规则推导**（`is_block`/
`analyzer.scope.kind`/production 尾关键字终结符），零硬编码语言知识。

## 世界 B 边界（对照 ADR-0006）

| 边界 | 状态 | 说明 |
|------|------|------|
| B4（世界 B 侧）indent_only 缺口 | 🔶 等价能力在 | 管线 fidelity 只有空行维度（世界 A `keep_blank`）；indent_only 分级未做管线级——本插件 indent pass 已能单独跑，等价能力存在，留待真实需求驱动（世界 A 侧见 renderer/renderer_architecture.md B4） |
| B5 世界 B 行上下文与 AST 分离 | ✅ 已解决 | 带结构行（拆行同步 contexts + 引擎兜底），行号漂移根治 |

> 缺口 4（世界 A/B 原语不互通，Doc IR align/fill vs 本插件 column_align/wrap）：
> 两世界各有取舍非必须统一，完整评估见 `renderer/renderer_architecture.md`。

## 文件职责

| 文件 | 职责 |
|------|------|
| `__init__.py` | 插件入口：`format_source` / pass 组装 |
| `engine.py` | 引擎：内建遍编排（`PassKind` + `criterion` 量化拒绝） |
| `boundary.py` | 结构边界扫描（token 流 → 每行 LineContext） |
| `grouping.py` | 格式化行分组工具 |
| `style.py` | formatter 风格参数加载（缩进/行宽） |
| `syntax.py` | 文本层事实：注释标点 + 指令前缀/名字（声明驱动的唯一读取点） |
| `passes/` | 内建 pass 族（`indent`/`ifdef`/`ifdef_annotate`/`column_align`/`inst_port`/`wrap`/`wrap_comments`） |
| `_capability.py` | 能力入口（`[capabilities]` 声明，见 `core/component_protocol.md`） |

## 验证

- `tests/languages/verilog/test_formatter*.py`（pass 行为单测）
- `tests/differential/`（vs verible-verilog-format 对拍，可选依赖）+ e2e 门禁
  （real 保真度 / 幂等，与世界 A 共享）
