# 进度条 — 0.1.5 刻度（性能与工具化收口）

> **用途**：回答"主线/发布到哪了"的单一视图。
> **本档是"刻度状态"的唯一来源**：只记刻度与判据状态，不记过程/数字/提交号
> （→ `CHANGELOG.md` 对应「块 N」条目）、不记待办（→ `TODO.md` / `ROADMAP.md`）。
> 其他文档只许指向本档，不复述（更新规律与全表见 `docs/README.md`「单一真相」）。
> **更新时机**：每轮收口改状态 + 替换「下一轮入口」（替换不追加）。
> 上限 60 行（`tests/policy/test_planning_doc_budget.py`）。

## 分界线

0.1.4 已发布（tag `v0.1.4` 与 `dev` 已推送；PyPI 未上传——缺凭证）。0.1.5 = 本期
刻度（**9 块**，含 gap 纳入调查；依据 2026-11-12 调研：check 耗时 elaborate 42–61%、
parse 23–39%，见 `docs/gaps/gap-semantic-performance.md`）。历史见 CHANGELOG / git log。

## 刻度（分母 = 9 块）

| # | 块 | 判据锚 | 状态 |
|---|----|--------|------|
| 1 | 性能基线 + 常驻测试面（含 C 语料解析耗时） | `gap-semantic-performance.md`「刻度 1」 | ✅ |
| 2 | 语义层优化①：端口源单遍索引（+ L1 残余①顺带） | 同档「刻度 2」 | ☐ |
| 3 | 语义层优化②：渲染 memo + 树遍历 | 同档「刻度 3」 | 🚧 |
| 4 | 增量 check 切片 0（warm+解析增量+全量语义） | 同档「刻度 4」 | ☐ |
| 5 | 注释正确性：C 注释归属 2 项 + 预处理跨度单一来源 | 同档「刻度 5」/ `TODO.md` §1.2 | ☐ |
| 6 | 工具化：renderer layout schema 校验 | 同档「刻度 6」 | ☐ |
| 7 | 工具化：外部 checker 协议（P2.6） | 同档「刻度 7」/ `gap-tpc-check-external-checker.md` | ☐ |
| 8 | 验证工程：fuzz 接受域统计 + 覆盖薄区 | 同档「刻度 8」/ `gap-verification-engineering.md` | ☐ |
| 9 | 0.1.5 收口（证据 + 排练 + 发布前文档） | `policy/release-checklist.md` | ☐ |

**当前 1 / 9（块 1 ✅；块 3 进行中：渲染 memo ✅，树遍历待作者拍板 `core/define.py`）**。
每块判据（"改前红"）与止损在锚档；开工顺序 = 1 → 2/3 → 4 → 5/6 → 7/8 → 9。
gap 纳入/不纳入逐条见 gap 档「Gap 纳入调查」；parser 解析回溯余量不纳入（0.1.6 候选，块 1 先量化）。

## 下一轮入口（每轮替换，不追加）

- **意图**：块 3a（渲染 memo）已落（证据 CHANGELOG）；下一轮开工**块 2（端口源单遍索引）**，
  用块 1 的 `tests/perf --compare` 守收益；块 3b 树遍历（`core/define.py`）待作者拍板。
- **待验证假设**：`UnitGraph` 图化面是否足以承载"重解析受影响子集"（需真实编辑数据）；
  失败记忆化需先重构 `sibling_counter` 计数语义（ROADMAP P2.3 记）。
- **台账**：0.1.4 已发布；0.1.5 块 1 ✅（`tests/perf` 基线 + nightly 入口）、块 3a ✅（渲染 memo），
  块 2 / 3b / 4–9 待开工。

## 估算依据（对照锚，可复核）

- 历史估算依据（主线 1 块数、T1–T3 提交数）与片段模式草稿 §6 的体量估算，均按归属记在
  `CHANGELOG.md` / git log 与 `docs/gaps/gap-fragment-mode.md`，本档不复制。
