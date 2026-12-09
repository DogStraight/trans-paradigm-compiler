# Gap — 抽象泄露未完成名单（锁定 2026-12-09）

- 状态：**锁定**（作者 2026-12-09 要求；一轮只修一项；需要决策的项先给上下文再讨论）
- 关联：`gap-cross-pack-duplication.md`（T4 台账）、`gap-engine-abstraction-audit.md`（T3）、
  `gap-language-penetration.md`、`gap-comment-string-span-consistency.md`、`ROADMAP.md`
- 本档只做**锁定与排序**：每项的现象/证据/方向以链接档为准，不复制细节（单一真相）。

## 规则

1. 一轮一项；上一项收口（或明确接受/止损）才开下一项。
2. 标 **决策** 的项：先给"问题/位置/现象/修复方向/影响面"，作者拍板后再动代码。
3. 当前能力外（深水/框架级）不排期，留 0.1.6；触发式项不占队列。
4. 完成即从本表删除；历史在 CHANGELOG/git log。

## A. 当前能力内、可立即排期

| 轮次 | ID | 项 | 决策? | 详情唯一来源 |
|---|---|---|---|---|
| R1 | D8 | `peek` 机制复核：证死则删 4 条声明 + 引擎支持；不死则登记保留理由 | 删除属机制取舍 | `gap-cross-pack-duplication.md` D8 |
| R2 | D5a | formatter 注释/指令拼写接 `comment_syntax`/token 协议（约 17 处） | 否 | 同档 D5(a) |
| R3 | D7 | C 符号路径：parser `register` 3 条 vs analyzer `name_path` 1 条 | **是**（哪边 canonical / 是否只加门禁） | 同档 D7 |
| R4 | D5b | formatter 输入契约：ifdef 家族生产不可达 | **是**（保留哪个契约） | 同档 D5(b) |

## B. 能力内，但要一个设计/触发决定（不排固定轮次）

| ID | 项 | 决策/触发 | 详情 |
|---|---|---|---|
| D6 | 空体宏策略声明化 | C 默认语义（保原文 vs splice） | 同档 D6 |
| T3-2 | C11/C23 拼写别名声明面 | 做别名表 or 显式接受 | `gap-engine-abstraction-audit.md` #2 |
| PKG | `[packaging]` 段 + 去 `_RULES_REL` 硬编码 | 触发=非 Verilog 打包需求 | `ROADMAP.md`「打包：规格跟随语言包」 |
| XF | C 默认管线 transform 空跑 | 无（低价值，可顺手） | 同档「其余观察」 |
| AST | 插件 AST-first（`_graph.py` 正则） | 触发=该子系统再动 | `gap-language-penetration.md` 残余 |
 
## C. 当前能力外（0.1.6 架构轴，不排期）

| ID | 项 | 为什么 | 详情 |
|---|---|---|---|
| D3 | 整型常量求值原语（3 套包内 + 引擎） | 新算子/字面量声明面 + 符号回调 | 同档 D3 |
| D10 | 定义索引统一（图/服务/postpass + C definitions） | 跨子系统 | 同档 D10 |
| SPAN | 注释/字符串跨度 4 套统一 | 跨 lexer/preprocessor/macro_expand | 同档「其余观察」+ `gap-comment-string-span-consistency.md` |
| NC | 引擎 `Node.content` 取值假设 | 框架级 | `gap-language-penetration.md` 残余 |

## D. 已接受（不修，仅登记）

| ID | 项 | 依据 |
|---|---|---|
| VAR | 变参占位 `"..."` 字面量 | ADR-0021 #10：无第二门不同占位写法，做不出可判别判据 |

## 关联条目

- 台账/细节：`gap-cross-pack-duplication.md`、`gap-engine-abstraction-audit.md`、
  `gap-language-penetration.md`、`gap-comment-string-span-consistency.md`
- 排期：`ROADMAP.md`「跨包重复收敛」；状态：`PROGRESS.md`
- 提醒：`policy/author-reminders.md`（R1/R6/R8：一次一类、别只做容易的、清单分类）
