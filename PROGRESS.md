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
indent/line_width 单一源）、D9 ✅；其余 D3/D5–D8/D10 → 0.1.6）。

## 接手顺序（resume，固定五步）
1. 本档「分界线 + 刻度 + 下一轮入口」→ 2. 开着的 `TODO.md`/`ROADMAP.md`（只做已登记项）→
3. `git log --oneline -20 -- docs/`（哪些设计被重新考虑过）→ 4. 相关 `docs/gaps/gap-*.md`
（先判「算不算要改」，别把接受项当 bug）→ 5. `pytest -m smoke`（~12s），再按影响面选测试档。
## 下一轮入口（每轮替换，不追加）

- **意图**：2026-12 调研四件 + README demo 均已收口（`TODO.md` §三只剩 gif 录制）。下一轮：
  Arch 节点上录 `expand` 动图（vhs，`scripts/demo/`），再按 `policy/release-checklist.md`
  做 0.1.5 收口（证据 + 排练 + 发布前文档同步）。
- **待验证假设**：类门禁只覆盖**字面量键**（f-string/变量拼接的动态键不在静态面，
  由运行时路径兜底）；`max_inline`（Doc IR 预算）与 `line_width`（硬折行）是不同真相，
  不合并（已落地为 `renderer.style` 的两个独立键）。块 4 热缓存上限 POC 已验证
  （生产化仍缺失效键/只读 AST 契约/编辑路径）；atom 候选索引 R2 留 0.1.6；全量
  packrat/失败记忆化经评审否掉。
- **台账**：0.1.4 已发布；0.1.5 块 1/3/6/10 ✅、块 2 主体 ✅（L1 拆出）；A 类 4 项 ✅；
  调研四件 3.1 ✅、3.2 ✅、3.3 ✅、3.4 ✅；
  T4-D9 ✅、D2 ✅；声明-消费脱节 ✅（字面量面）、知识层 ✅（MODEL_INDEX）；
  README demo 门禁 ✅（块内命令即真相）；块 4/5/7/8/9 待开工。

## 估算依据（对照锚，可复核）

- 历史估算依据（主线 1 块数、T1–T3 提交数）与片段模式草稿 §6 的体量估算，均按归属记在
  `CHANGELOG.md` / git log 与 `docs/gaps/gap-fragment-mode.md`，本档不复制。
