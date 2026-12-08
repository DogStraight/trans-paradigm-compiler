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
T4 跨包重复轴见 `gap-cross-pack-duplication.md`（D1 ✅ → 块 10；D2 部分 ✅（死配置+缩进源）、
D9 ✅；其余 D2 行宽/D3/D5–D8/D10 → 0.1.6）。

## 下一轮入口（每轮替换，不追加）

- **意图**：T4-D2 第一步已落（`[formatter.style]` 死配置修复 + 缩进单一源
  `renderer.style.indent`，证据 CHANGELOG）；下一轮二选一：D2 剩余**行宽单一源**
  （formatter `max_line_width` vs ST003，注释自认"改一处须同步"）或工程短板 P1
  **门禁自证**（扫描面下限 + per-mutation timeout + 干净快照跑）。
- **待验证假设**：`max_inline`（Doc IR 预算）与 `max_line_width`（硬折行）已定性为
  不同真相、不合并；行宽是否合并仍待定（合并需跨 formatter/linter 的声明面决策）。
  块 4 热缓存上限 POC 已验证（`tools/warm_cache_poc.py`：tv80 冷 9.75s → 缓存解析
  1.50s、诊断逐码相等；生产化仍缺失效键/只读 AST 契约/编辑路径）；atom 候选索引 R2
  留 0.1.6（须 trivia/macro 兜底 + C 语料门禁）；全量 packrat/失败记忆化经评审否掉。
- **台账**：0.1.4 已发布；0.1.5 块 1/3/6/10 ✅、块 2 主体 ✅（L1 拆出）；A 类 4 项 ✅；
  T4-D9 ✅、D2 部分 ✅（行宽待定）；块 4/5/7/8/9 待开工。

## 估算依据（对照锚，可复核）

- 历史估算依据（主线 1 块数、T1–T3 提交数）与片段模式草稿 §6 的体量估算，均按归属记在
  `CHANGELOG.md` / git log 与 `docs/gaps/gap-fragment-mode.md`，本档不复制。
