# 进度条 — 0.1.5 刻度（性能与工具化收口）

> **用途**：回答"主线/发布到哪了"的单一视图。
> **本档是"刻度状态"的唯一来源**：只记刻度与判据状态，不记过程/数字/提交号
> （→ `CHANGELOG.md` 对应「块 N」条目）、不记待办（→ `TODO.md` / `ROADMAP.md`）。
> 其他文档只许指向本档，不复述（更新规律与全表见 `docs/README.md`「单一真相」）。
> **更新时机**：每轮收口改状态 + 替换「下一轮入口」（替换不追加）。
> 上限 60 行（`tests/policy/test_planning_doc_budget.py`）。

## 分界线

0.1.4 已发布（tag `v0.1.4` 与 `dev` 已推送；PyPI 未上传——缺凭证）。0.1.5 = 本期
刻度（**10 块**：9 块含 gap 纳入调查，2026-11-12 立；块 10 = T4-D1 用户可见缺陷，
2026-11-27 前移；依据 2026-11-12 调研：check 耗时 elaborate 42–61%、
parse 23–39%，见 `docs/gaps/gap-semantic-performance.md`）。历史见 CHANGELOG / git log。

## 刻度（分母 = 10 块）

| # | 块 | 判据锚 | 状态 |
|---|----|--------|------|
| 1 | 性能基线 + 常驻测试面（含 C 语料解析耗时） | `gap-semantic-performance.md`「刻度 1」 | ✅ |
| 2 | 语义层优化①：端口源单遍索引（+ L1 残余①顺带） | 同档「刻度 2」 | 🚧 |
| 3 | 语义层优化②：渲染 memo + 树遍历 | 同档「刻度 3」 | ✅ |
| 4 | 增量 check 切片 0（warm+解析增量+全量语义） | 同档「刻度 4」 | ☐ |
| 5 | 注释正确性：C 注释归属 2 项 + 预处理跨度单一来源 | 同档「刻度 5」/ `TODO.md` §1.2 | ☐ |
| 6 | 工具化：renderer layout schema 校验 | 同档「刻度 6」 | ✅ |
| 7 | 工具化：外部 checker 协议（P2.6） | 同档「刻度 7」/ `gap-tpc-check-external-checker.md` | ☐ |
| 8 | 验证工程：fuzz 接受域统计 + 覆盖薄区 | 同档「刻度 8」/ `gap-verification-engineering.md` | ☐ |
| 9 | 0.1.5 收口（证据 + 排练 + 发布前文档） | `policy/release-checklist.md` | ☐ |
| 10 | 工具化：检查规则激活/元数据面统一（T4-D1，用户可见缺陷） | `gap-cross-pack-duplication.md`「D1」 | ✅ |

**当前 4 / 10（块 1、3、6、10 ✅；块 2 主体 ✅、L1 残余①拆出）**。
每块判据（"改前红"）与止损在锚档；开工顺序 = 1 → 2/3 → 4 → 5/6 → 7 → 8 → 10（收口前必修）→ 9。
gap 纳入/不纳入逐条见 gap 档「Gap 纳入调查」；parser 解析回溯余量不纳入（0.1.6 候选，块 1 先量化）；
T4 跨包重复轴见 `gap-cross-pack-duplication.md`（D1 ✅ → 块 10；D2 ✅（两处死配置 +
indent/line_width 单一源）、D8 ✅（C 改用 peek）、D9 ✅、D5(a) ✅（formatter 文本层单源）、
D5(b) ✅（两条入口输入契约 + 门禁）、D7 路径面 ✅（符号取名路径对齐 + 门禁；残余触发式）；
其余 D3/D6/D10 → 0.1.6）。

## 接手顺序（resume，固定五步）
1. 本档「分界线 + 刻度 + 下一轮入口」→ 2. 开着的 `TODO.md`/`ROADMAP.md`（只做已登记项）→
3. `git log --oneline -20 -- docs/`（哪些设计被重新考虑过）→ 4. 相关 `docs/gaps/gap-*.md`
（先判「算不算要改」，别把接受项当 bug）→ 5. `pytest -m smoke`（~12s），再按影响面选测试档。
## 下一轮入口（每轮替换，不追加）

- **意图**：锁定队列 `gap-abstraction-leak-backlog.md` 的 **A 类已清零**（D8/D7/D5a/D5b 收口）。
  下一项从 B 类挑（需决策/触发）：D6 空体宏策略声明化、C11/C23 别名声明面、`[packaging]`、
  C transform 空跑、AST-first；按作者指示"一次一类、先给决策上下文"再动。
- **待验证假设**：formatter 文本层事实已单源（`syntax.py::TextStyle`，D5a ✅）；条件编译的
  **语义分组**留在插件（声明面只给"哪些名字是指令"，无分组），触发式再声明化。
  C 符号取名路径两处已对齐（D7 A 路径 ✅），残余 = 自建语义 API vs 引擎原语（触发式）。
  formatter 两条入口 = 两种操作（D5b ✅）：管线入参是 marker（0 条指令行，门禁锁输入侧）。
- **已知要更正的结论**：D5 台账原写"硬编码 8+ 处"——实测 **17 处 / 47 个常量 / 8 个文件**；
  D5b 旧 "生产 0 / 直调 3 条" 复测为 **0 / 4 条**；D7 原写"路径列表已不一致"——实测两处站点
  漂移（Declaration 3 vs 1、ParamDecl 4 vs 2），analyzer 还把 `typedef int (*fp)` 归成 `function`。

## 估算依据（对照锚，可复核）

- 历史估算依据（主线 1 块数、T1–T3 提交数）与片段模式草稿 §6 的体量估算，均按归属记在
  `CHANGELOG.md` / git log 与 `docs/gaps/gap-fragment-mode.md`，本档不复制。
