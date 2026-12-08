# 文档对齐约定（文档 ↔ 代码双向定位）

> 制度：原 `docs/README.md`「注释对齐约定」段，2026-09-05 抽出与门禁工具同层
> （`policy/`）——制度由工具强制：`check_doc_refs.py`（D1/D2/D3/D4 门禁）+
> `doc_sync.py`（rename/delete 引用同步）。目的：模型维护时**直接跳转**到
> 实现/验证位置，不做模糊搜索。

## 1. 代码 → 文档（`Doc:`）

每个模块文件头 docstring 末行声明对应文档条目：

```python
"""
scanner.py — 两阶段 Linter 编排器。

Doc: linter/linter_architecture.md   # 文件级引用（稳定，不随章节锚点漂移）
"""
```

## 2. 文档 → 代码（`Impl:` / `Test:`）

文档关键章节/ADR 条目声明实现与验证位置，精确到符号：

```markdown
> Impl: linter/scanner.py::LinterScanner.scan
> Test: tests/engine/linter/test_linter_discovery.py
```

## 3. 跳转表（`MODEL_INDEX.md`）

所有对齐条目的汇总表——模型改造前的第一站。新增对齐时同步更新该表。

## 维护规则

- **新增知识单元**（新模块/新决策/新机制）：三处同步——文件头 `Doc:`、文档 `Impl:`、`MODEL_INDEX.md` 一行。
- 引用的是"知识单元"级对齐（模块/关键符号），**不是每行注释**——避免成为新的维护负担。
- 符号重命名后更新 `Impl:` 与 `MODEL_INDEX.md`；`MODEL_INDEX` 的 `::` 锚点由
  `check_doc_symbols.py` 机械核对（不再依赖 grep + 人眼）。

## 引用纪律（锚稳定机制，不锚 ADR）

**`docs/decisions/`（ADR）是经常变动的部分**——accepted 完成即删、编号可复用、
长期 draft 并入 ROADMAP 后删（历史 git log）。因此：

- 代码 `Doc:` 头 / `MODEL_INDEX` 导航 / 正文叙述引用一律指向**稳定的机制文档**
  （子包架构文档、README、policy 制度），**不引 `decisions/NNNN-*.md` 作锚**。
- 机制文档要提"为什么/决策出处"时，**内联简短说明**（事故/动机一句话），不写
  "见 ADR-NNNN" 委托编号——ADR 删了委托就断。
- ADR 文件内部（如 `superseded by NNNN`）与 `decisions/README.md` 属例外
  （同层引用）。
- 归档已删 ADR 时：把机制文档里的 "决策依据见 ADR-NNNN" 改为内联"为什么"，
  Doc:/导航改指机制落点；正文里的 `（ADR-NNNN）` 决策标签可保留为历史编号
  （git log 可追）或改指机制，不新增此类引用。

## 门禁与同步

- `check_doc_refs.py`：D1（Doc: 目标存在）/D2（导航索引条目存在）gate +
  D3（Impl:/Test: 文件级，含 blockquote 续行）/D4（孤儿）info。
- `check_doc_symbols.py`：`MODEL_INDEX.md` 的 `path::symbol` 锚点 gate（AST 验符号
  存在，不 import 代码；`Class.method`、`self.x` 实例属性、斜杠/花括号并列均支持）。
- `doc_sync.py`：rename/delete 时批量清理机械可清引用（Doc: 行 / 索引表格行），
  正文叙述引用（`references.md「章节」`）列人工清单。

## 删除判据（先证后删，协作方清单）

删除动作必须命中判据 + 给证据；说不出判据不删。（原 ADR-0011 全表，2026-09-08
归档迁入；AGENTS「硬约束」为简版。）

**代码删除判据**

| # | 判据 | 证据 |
|---|------|------|
| A1 | 无引用死代码 | grep 零调用/零导入 |
| A2 | 双实现（功能重复） | 另一处等价或超集（diff） |
| A3 | 决策已变的过时实现 | git log + ADR/落档 |
| A4 | 归属错 → **移动非删** | 目录职责表 |
| A5 | 结构不一致（编号/形态） | 与同类目录形态对比 |

**注释/docstring 删除判据**

| # | 判据 | 证据 |
|---|------|------|
| B1 | 零信息增量（复述代码/空话） | 删除后信息零损失 |
| B2 | 与权威源重复（清单/罗列） | 权威源存在（就近 docstring/子包架构文档） |
| B3 | 引用已删目标（过时事实） | 目标不存在（D1 门禁可抓） |
| B4 | 编辑残留（双 docstring/路径注释） | 结构异常（连续两个 docstring） |
| B5 | 过时注记（待补已补/路径已变） | 注记所指状态已变化 |

**文档删除判据**

| # | 判据 | 证据 |
|---|------|------|
| C1 | 一次性计划已完成 | docs/README 纪律（成果入 CHANGELOG） |
| C2 | 与代码漂移且无维护 | D3/D4 门禁辅助 + 内容对照 |
| C3 | 与权威文档重复 | 单一权威源原则 |
| C4 | 版权/外部分发风险 | MANIFEST 排除先例 |

**反判据（不是删除理由——防误删）**

| # | 反判据 | 理由 |
|---|--------|------|
| X1 | "看起来没用"（无证据） | 违反先证后删 |
| X2 | 历史调研/决策记录（references.md/ADR） | 落档纪律：git log 无法承载"为什么" |
| X3 | 个人思考沉淀 | 分层纪律：不对齐不套删除约定 |
| X4 | CHANGELOG 历史条目 | 发布记录不可篡改 |

## 容量上限（规划/登记文件）

`TODO.md`、`ROADMAP.md`、`PROGRESS.md`、`DRAFT.md`、`docs/gaps/gap-*.md`、`docs/decisions/NNNN-*.md`
各有行数上限，由 `tests/policy/test_planning_doc_budget.py` 守（口径与数字见该
测试 docstring）。动机：这类文件的老化形态不是"写错"，而是**已完成的过程叙述
不断沉积**，把未完成项稀释到读不出来。因此：

- 超限的处理方式**只有两种**：删旧条目（判据同上表）或把内容搬到归属正确的
  位置（现状边界 → `gaps/`；过程/结果 → CHANGELOG + 测试；机制 → 就近子包文档）。
- 提高上限 = **显式决策**（改测试里的常量并在提交信息里说明），不是默认动作。
- `DRAFT.md` 是短期暂存区，不是第二个 TODO：每条须在下一次相关改动/收尾轮落定
  出口（修 → TODO；接受 → gaps；立项 → ROADMAP；判废 → 删），清空即删本文件。
