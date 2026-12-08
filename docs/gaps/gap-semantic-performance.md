# Gap — 语义层性能（check 耗时结构 / 优化方向）

- 状态：**已测量（2026-11-12，0.1.5 调研）**——本档记测量口径、结构与候选方向；
  优化**未立项**（作者定 0.1.5 范围后再开）
- 关联：`ROADMAP.md` P2.3（验证吞吐）/ P3.4（增量 check）/ P3.5（PyO3）；
  `gap-verification-engineering.md`（吞吐边界与增量边界）
- 参照：`policies/` 无关；口径 = 单次运行墙钟 + cProfile 相对占比（后者有 profiler 放大，
  只用于定位热点，不用于声称绝对加速）

## 测量口径（可复核）

| 项 | 值 |
|---|---|
| 输入 | `tests/e2e/samples/real/ref/ref_tv80_core.v`（169,628 字符 → 展开 170,327；22,604 tokens；127 顶层单元）；`ref_picorv32.v`（94,663 字符） |
| 入口 | `ProjectChecker(rules_dir="grammar/verilog", ext_dirs=[]).check([file])`；format = `python main.py format <file>` |
| 本机 | Windows / Python 3.14（`D:\Python\python.exe`） |
| 脚本 | `.scratch/research_015/profile_pipeline.py` / `profile_phases.py`（一次性，不入库） |

## 阶段墙钟（单入口，单位秒）

| 阶段 | tv80 | 占 check | picorv32 | 占 check |
|---|---|---|---|---|
| discover + parse | 6.83 | **22.6%** | 5.52 | **39.0%** |
| elaborate（精化/信号图） | 18.32 | **60.6%** | 5.92 | **42.0%** |
| analyze（postpass） | 2.75 | 9.1% | 2.70 | 19.1% |
| collect | 0.01 | ~0 | 0.01 | ~0 |
| **check 合计** | **30.25** | 100% | **14.15** | 100% |

format（tv80，CLI 含进程启动）：**14.59s** ≈ 宏展开 0.82 + 词法 0.40 + parse 12.48 +
渲染 ~0.9 ⇒ **parse 约占 format 的 86%**。

## 热点（cProfile，tv80 check，profiled 100.4s，仅相对）

- `_elaborate` **65.9s**（66%）：`solve_signal_graph` **63.7s** → `_sg_connections` 60.4 →
  `_sg_named_connection` 60.4 → `_sg_emit_penetrated` 60.4 → `_resolve_port_drivers` 60.4 →
  `_port_driver_sources` 60.4 → **`_port_src_from_procs` 47.4s（60 次调用）**。
- 通用树/渲染开销：`core.define.iter_children` **3,320,483 次调用**（tottime 15.7s）、
  `iter_nodes` 1,317,596 次（tottime 3.5s）；`render_subtree`/`Renderer.render` **41,288 次**
  （累计 34.1s；`_graph._render` 每目标一次）。
- `_discover_all` 23.6s（24%，解析/发现）。

## 机制结论（为什么这么慢/哪里可省）

1. **端口驱动源是 per-port 全树扫描**：`_port_driver_sources` 按 `(module, port)` 缓存，
   但每个 port 仍调 `_port_src_from_procs` / `_port_src_from_assigns` 扫**整个单元子树**、
   且对每个赋值节点 `_render(target)` 后与 port 比较 ⇒ 成本 ≈ O(端口数 × 单元节点数)。
   单遍 per-module 建 `{signal → sources}` 索引可把乘数降为 1（预期 elaborate 大降，需实测）。
2. **渲染未按节点身份复用**：同一目标节点在多次端口求解中反复 render。
3. **树遍历走生成器且每层重建**：`iter_children` 3.3M 次调用是纯 Python 开销大头之一。
4. **增量 check 的天花板**：现有解析层增量只能省 discover+parse（tv80 22.6% / picorv32 39%）；
   要"编辑→亚秒反馈"必须攻语义层（elaborate），所以 P3.4 的语义失效模型是核心，不是可选。

## 0.1.5 候选方向（未实施；先证后改）

| # | 方向 | 预期待办 | 判据（要能红） | 止损 |
|---|---|---|---|---|
| 1 | 端口源单遍索引（语言包 `_graph.py`） | 消除 per-port 全树扫描 | 诊断逐字节相等 + tv80 check 降 ≥20% | <10% 即放弃并落档 |
| 2 | 渲染 memo（按 `id(node)`，随求解器生命周期） | 41k 次渲染 → 显著下降 | 同上 + 渲染调用数记录 | 缓存命中 <50% 放弃 |
| 3 | 树遍历优化（`core.define.iter_children/iter_nodes`） | 削生成器开销 | 微基准 ≥30% 且全量回归绿 | 引入子节点缓存后语义风险 → 停止 |
| 4 | 增量 check 切片 0（warm + 解析层增量 + **全量**语义） | 先测上限（仅省 parse） | tv80 ≥1.3x / picorv32 ≥1.5x 才继续 | 低于阈值 → 直接转语义失效模型 |
| 5 | 性能常驻测试面（`tests/perf/` + 基线 ratchet） | 把本档口径变成门禁 | 基线外新增即红；CI/nightly 有入口 | 无 |

## PyO3（P3.5）判据（本档结论：暂缓）

- **格式路径** parse 占 86% ⇒ PyO3 潜在收益大；**check 路径** parse 只占 23–39% ⇒ 单独 PyO3
  对 check 上限 ~1.2–1.3x。
- 先吃纯 Python 算法收益（上表 1–3；消除重复扫描/渲染比换语言更便宜，且不引入 ABI 矩阵）；
  PyO3 **触发条件** = 优化后 format 仍需 ≥2x 且 parse 仍是首要项（或 check 的 parse 占比升到
  首位）；届时再评估 abi3 wheel × Python 3.11–3.13 × 三 OS 的构建与维护成本。
- 与增量关系：编辑路径已有解析层增量（tv80 语句级 67x），PyO3 的增量收益主要落在**冷启动
  全量** format/check，不替代 P3.4。

## 0.1.5 块 1 落地（性能基线）

候选 5 已实施：`tests/perf/run_perf.py` + `tools/baselines/perf_baseline.json`（4 场景、
校准归一化 ratio、CV≤10% 才可录基线、场景增删/劣化 >10% 红、基线缺失 exit 2）；
nightly 入口 `--compare`。口径/命令见 `tests/perf/README.md`；本档 2026-11-12 的实测数字
已作为初始基线落盘（机器元信息在基线 JSON 内）。

## 0.1.5 块 3a 落地（渲染 memo）

`grammar/verilog/plugins/elaboration/_graph.py::_GraphRunner._render` 加 per-run
`{id(node): 文本}` memo：**tv80 服务渲染 41,288 → 1,455 次（-96.5%）**，verilog 诊断基线
5548 条不变；perf 旧基线对比 `tv80_check -38.2%`、`picorv32_check -17.9%`。
**块 3b（`core/define.py::iter_children/iter_nodes` 树遍历）未做——待作者拍板**
（跨语言面，风险高于插件侧）。

## 0.1.5 块 2 落地（端口源单遍索引）

`_GraphRunner` 的 `_port_driver_sources` 从"按端口各扫一遍单元子树"改为
`_module_sources` 单遍建 `{信号: [assign/inst/proc 裸源]}` 再按端口取（per-run 缓存）：
**tv80 check -32.4%（17.15→11.60s）、picorv32 -10.8%**，诊断基线 5548 不变。
**L1 残余①未做**（仍以渲染文本比较信号名、正则判简单信号名）——从块 2 拆出。

## 块 3b 调研：遍历次数墙的业界解法（2026-11-15）

问题不是"树大走得慢"（tv80 单次完整遍历仅 **0.12s / 19,650 节点**），而是**小遍历被重复调用**：
一次 check 内 `iter_nodes` **352,962 次**、`iter_children` **1,216,657 次**，cProfile 下
`iter_children` tottime 5.8s——每次调用的固定开销（generator + `seen` set + `vars()` 扫描）
被次数放大。业界 5 类解法（单遍访问器 / 查询图 memo / 持久化树 / 扁平 CST+子索引 / 目的分类索引）
的取舍：成熟系统不是单用其一，而是"单遍/索引降低次数 + 扁平子访问降低单次成本 + 有
失效域的缓存"组合；tpc 当前阶段选 **⑤ 目的分类索引 + 按用途去重**（analyzer 服务层、
可逐插件迁移、低契约风险），不选 ①/②/③ 全量形态（改插件协议/增量语义/不可变 AST），
也不选**无失效域的纯遍历缓存**（反例：朴素缓存原型诊断 1097→1189）。调研全文见
CHANGELOG 2026-11-15 与 git log（本档只留结论与块 3b 落地判据）。

## 0.1.5 块 3b 落地（冻结期 children 缓存，2026-11-15）

按调研结论做了**比 ⑤ 更直接的一招**（对应"缓存遍历结果"的最小安全形态）：
`Node.iter_children` 加缓存窗口，只在发现完成后的**精化 + 语义分析**窗口启用；
解析/transform 阶段禁用。**先证后改的关键反例**：不带失效域的朴素缓存原型使
诊断 1097→1189（说明"缓存必须带冻结契约"），冻结窗口版本诊断基线 5548 不变、C 基线 0、
全量 4605 passed。实测 **tv80 check 11.53→8.17s（-29.1%）**、picorv32 **-31.1%**、
format **-20.8%**、crc32 **-8.7%**；缓存登记 `core/global_state.py` TRACKED；
契约测试 `tests/engine/core/test_children_cache.py`。

后续（可选）：⑤ 目的索引（按节点类型倒排）可进一步消掉"每个 check 仍线性扫一遍
缓存元组"的成本；④ 的更进一步（扁平/区间）留 0.1.6 评估。参考：
[Roslyn red-green](https://learn.microsoft.com/en-au/archive/blogs/ericlippert/persistence-facades-and-roslyns-red-green-trees)、
[rust-analyzer/salsa/rowan 调研](https://raw.githubusercontent.com/PetarKirov/sparkles/refs/heads/main/docs/research/parsing/rust-analyzer.md)、
[Clang RecursiveASTVisitor](https://clang.llvm.org/doxygen/classclang_1_1RecursiveASTVisitor.html)、
[ESLint custom rules（visitor）](https://eslint.org/docs/latest/extend/custom-rules)、
[tree-sitter parsing](https://tree-sitter.github.io/tree-sitter/using-parsers)、
[salsa](https://github.com/salsa-rs/salsa)、[rowan](https://github.com/rust-analyzer/rowan)。

## 0.1.5 R1 落地与 C 试做否掉（2026-11-18）

外部评审（解析/算法两位）结论：剩余算法空间小、不在回溯，主要是"派生数据重复计算"与"重复语法遍/全树扫"。

**R1（已落地，-6.8% check）**：FOLLOW 预编译索引、`_prod_refs_block` 缓存、`_get_prod_features`
键=production 串、pratt 表装配期预算、`_skip_types_tuple`。tv80 8.21→7.66s、picorv32 -7.9%、
format -9.9%、crc32 -5.0%；AST 指纹相同、lint accuracy 33/33、诊断基线不变。

**C（冻结期节点索引，试做后否掉）**：实现 `AstIndex`（preorder+kind 倒排+模块区间）并迁
`hier/latch/inst` 三个 postpass；同代码强制 `ast_index()`=None 的干净 A/B：**7.38s vs
7.46s（-1.1%，略慢）**。原因：块 3b children 缓存把全树扫压到 ~19ms，只迁 3 个 postpass
抵不过建表 ~20ms/文件；拿满收益须连精化插件（需框架 API）一起迁，0.1.6 再评。
止损（迁移 3 插件后 ≥4%）未达 ⇒ 回退 C，保留 R1。

**评审留下的"不做"**：全量 packrat/失败记忆化（重复失败仅 3%）/GLR-Earley/salsa；R2 留 0.1.6。

## 0.1.5 块 4 POC（同进程解析缓存上限，2026-12-06）

`tools/warm_cache_poc.py` 只测上限（冷跑 vs 复用 `FileResult` 跳过 discover/parse；
elaborate/analyze 照常），**先烧 CPU 到频率稳态**——本机首跑吃 Boost 3.5s、稳态 9.5s，
不烧会把频率加速误当缓存加速。实测 tv80：冷 **9.75s** → 缓存解析 **1.50s**（0.15），
诊断码集合逐码相等；上限成立，剩余 ~1.5s = elaborate+analyze。生产化仍缺三件事
（POC 未覆盖）：① 缓存键/失效（path+mtime+size+配置签名；编辑/切语言即失效）；
② AST 只读契约；③ 编辑路径（POC 是重复读同一文件，不是编辑后增量）。复跑
`python tools/warm_cache_poc.py --burn 5`。

## 冷启动分解（2026-12-09 实测，单文件 CLI）

起因：README 演示动图里 `tpc expand` 要等 7.5s（录制机 i3-2365M），用户报"有反应延迟"。
把一次 `expand` 拆开看，**13 行文件的解析+变换+渲染只占 ~67ms（热进程）**，其余全是每次调用重付的装配：

| 步骤 | Windows（SSD，3.13） | 录制机（Arch，3.14，HDD） |
|---|---|---|
| `python -c pass` 底噪 | 117ms | 1000ms（`sum(range(1e7))` 基准同样慢 4×） |
| `ConfigRegistry.load_all`（86 个 TOML） | 87ms | 438ms |
| `setup_grammar`（265 条产生式 + EXT 注入） | 106ms | 1229ms |
| `Lexer()` | 92ms | 625ms |
| `LinterScanner()`（内部再 load_all+setup_grammar+Lexer 各一遍） | 185ms | 1737ms |
| `Renderer()` | 29ms | 288ms |
| 合计 CLI 墙钟 `tpc expand` | ~1.05s | ~7.5s |

结论：慢在**装配**不在算法。热进程内跑同一条命令 67ms（Windows），冷启动 1.05s ⇒ 93% 是装配。
录制机的绝对值另有 9–10× 放大（老 CPU + HDD + 3.14），但比例一致。

### 否掉的尝试（2026-12-09）

**linter 懒构建**（`_PIPELINE_SHARED` 存 factory、`cached_scanner(shared)` 首次调用才建）：
改完 `expand`/`format`/`lint` 墙钟 1061/1049/545ms vs 改前 1054/1045/561ms —— **无差别**。
成因：管线的每条命令都过 `_stage_lint`（`no_lint` 只由语言包 `[commands].lint` 决定，
verilog 全是 true），所以 expand 本来就要建扫描器，"省掉不跑 lint 的命令" 这个假设不成立。
改动已撤回；若将来某语言包把 `expand` 的 `lint` 关掉，那份收益才兑现（届时重新引入）。

真正的方向（未开工，需单独立项）：① 让 `LinterScanner` 复用管线已建的 `rules`/`lexer`
（省掉它内部重复的 load_all+setup_grammar+Lexer）；② 把装配结果按配置签名落盘缓存。

## 不做 / 否掉

- 不做"为 PyO3 而 PyO3"：无实测瓶颈点就重写 = 把风险换成维护成本。
- 不做"语义增量先于测量"：先做上表 1–3，再按新结构决定失效模型优先级。

## Gap 纳入调查（2026-11-12，作者要求）

本期目标 = **性能**（check/format）+ **工具化收口**；纳入判据 = 与目标接近 **或** 改动部件相同。
逐 gap 调查后的处置：

| gap | 关系（目标/部件） | 处置 |
|---|---|---|
| `gap-incremental-parse` | 同目标（增量 check）/同部件（`parser/incremental.py`） | **块 4 内**：残余项登记（叶子 span 补齐 / 多编辑累积 / 符号门控）；切片 0 只测「解析增量 + 全量语义」 |
| `gap-unit-graph` | 同部件（图化，块 4 前置） | "图之上做增量失效"的触发 = 块 7 开工 ⇒ 归 **0.1.6 语义失效模型**（块 4 只做切片 0，不承诺图级失效） |
| `gap-language-penetration` | 同部件（`_graph.py`） | 残余①（插件侧 AST-first 改写）**顺带进块 2**（ADR-0021 #7 触发 = 该子系统再动）；残余②（引擎取值形态假设）不纳入（框架级） |
| `gap-comment-string-span-consistency` | 近目标（注释正确性）/异部件（preprocessor + lexer） | B 侧「跨度单一来源（向词法捕获器要跨度）」进**块 5**；A 侧 yaml 块标量语义化不纳入（触发 = 往返保真需要） |
| `gap-language-pack-scope`（注释已知偏差） | 同目标（C 注释归属） | **块 5**（`TODO.md` §1.2 两项） |
| `gap-formatter-line-behavior` | 同部件（renderer） | 只纳入相邻的 **layout schema**（块 6）；空档 7/8（注释邻接 / framework 级判据）**不纳入** |
| `gap-tpc-check-external-checker` | 近目标（工具化） | **块 7**（gap 档协议已备；P2.6） |
| `gap-verification-engineering` | 同目标（验证/吞吐基础设施） | 项 1（fuzz 接受域统计对拍）与项 7（覆盖薄区 transform/renderer）进**块 8**；项 2–4 接受不改 |
| 解析回溯余量（原 `gap-parser-backtracking` / `gap-c-real-corpus` 已按收口删除） | 近目标（性能） | 块 1 把 **C 真实语料解析耗时**纳入基线；优化（atom FIRST 预过滤，须带宏/占位兜底）**不纳入本期**（0.1.6 候选；证据 CHANGELOG 块 2 / #52） |
| `gap-semantic-elaboration-boundaries` | 同部件（elaboration） | 仅作块 2/3 的**边界约束**（Elaboration 深度/宽度/CDC 为接受范围，不纳入） |
| 其余（`gap-c-*` 已收口、`gap-feature-scatter`、`gap-engine-abstraction-audit`、`gap-fragment-mode`、本档本体） | — | 不纳入（已收口 / 非本期目标） |

## 0.1.5 刻度（9 块，2026-11-12 立；块 10 = T4-D1，判据见 `gap-cross-pack-duplication.md`）

| # | 块 | 判据（"改前红"） | 止损 |
|---|---|---|---|
| 1 | 性能基线 + 常驻测试面（含 C 语料解析耗时） | `tests/perf/` 场景基线与 ratchet（新增/劣化 >10% 红；基线缺失 exit 2）+ CI/nightly 入口 | 场景 CV >10% ⇒ 预热/三次取中位再立基线 |
| 2 | 语义层优化①：端口源单遍索引（+ L1 残余①顺带） | 诊断逐字节相等 + tv80 check 降 ≥20%；L1 判据②（声明面缺失探针）在该文件不新增渗透 | <10% 放弃并落"已试"；L1 项与原结构冲突则从块 2 拆出 |
| 3 | 语义层优化②：渲染 memo + 树遍历 | 渲染调用数降 ≥50%、诊断相等；树遍历改动全量回归绿 | 单项 <10% 放弃；树遍历若引入子节点缓存语义风险 ⇒ 停止 |
| 4 | 增量 check 切片 0（warm + 解析层增量 + 全量语义） | 单文件编辑重查 tv80 ≥1.3x / picorv32 ≥1.5x，且结果 = 全量 | 低于阈值 ⇒ 只落测量/决策档；语义失效模型转 0.1.6 |
| 5 | 注释正确性：C 注释归属 2 项 + 预处理注释/字符串跨度单一来源（B 侧） | C 两项既有判据 + B 侧两条近似断言改为正确行为且真实语料诊断基线不涨 | B 侧若需改 `clean_to_raw` 契约（超范围）⇒ 只落 C 两项，B 侧另立 |
| 6 | 工具化：renderer layout schema 校验 | 非法布局（拼错原语键/类型）fail-fast（明确错误 + 非零退出）；合法布局渲染字节不变 | schema 若侵入布局表达式解析主路径 ⇒ 退回评估 |
| 7 | 工具化：外部 checker 协议（P2.6） | 语言包可声明外部 checker（命令/输出解析）+ 诊断归一化；无声明时行为不变；veryl 本体先验证 | 协议需引擎能力位变更 ⇒ 先落声明面（块标 partial） |
| 8 | 验证工程：fuzz 接受域统计对拍 + 覆盖薄区 | 随机合法程序批量对拍 Verible（接受/差异分类可解释、不新增未解释差异）；transform/renderer 薄区补测到约定阈值 | Verible 不可用 ⇒ 用仓内语料统计替代并标 partial；对拍无解释差异 ⇒ 停止扩大 |
| 9 | 0.1.5 收口（证据 + 排练 + 发布前文档） | `ci_rehearsal` 16 步 + wheel PASS；e2e FAIL 0；lint recall/FP 门禁；版本切段与文档同步 | 任一门禁红 ⇒ 不进入发布态 |