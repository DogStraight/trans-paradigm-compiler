# tools/ — 开发自查工具

> 从 `AGENTS.md` 迁出的工具清单（2026-09-18）。这些工具**不进日常门禁**（多为分钟级或有外部依赖），
> 只在对应场景人工/按需跑；**门禁那几条**（`check_hardcode` / `check_doc_refs` / `check_invariants`）
> 在 `policy/` 下并挂 CI，不在此列。
>
> 基线数据在 `tools/baselines/`；本目录只放**可执行脚本**。

## 快速索引（按问题找工具）

| 我想… | 用这个 |
|---|---|
| 确认"这轮改动有没有零变化/只有预期变化" | `ab_pipeline_compare.py` |
| 算结构性改动收益、判主线是否收口 | `structural_score.py` |
| 看"加一个功能要碰几处" | `feature_sites.py` |
| 查"引擎语义一改，哪些语言包配置要跟着改" | `config_sites.py` |
| 验证"块 4 同进程解析缓存上限"（块 4 前置 POC） | `warm_cache_poc.py` |
| 怀疑门禁失灵（门禁还在不在握着东西） | `check_gate_efficacy.py` |
| 找冗余文件/草稿残留/悬空引用 | `scan_redundant.py` |
| 找同构重复的测试用例 | `scan_test_redundancy.py` |
| 找「短重复」：十几行的整段复制（含工具自己） | `scan_short_dupes.py` |
| 找逐部件冗余代码（零引用 / 未使用形参 / 纯转发） | `scan_redundant_code.py` |
| 按改动选测试（日常快反馈；不决定 CI/发布） | `affected_tests.py` |
| 查某语言包还差哪些构造没被接受 / 没渲染 | `c_acceptance.py` / `render_coverage.py` |
| 查引擎里还有没有语言知识渗透 | `lang_penetration.py` |
| 判断某个测试是不是"靠语言包声明才成立" | `min_pack_probe.py` |
| 查代码是否依赖平台默认编码 / 路径分隔符 | `check_platform_encoding.py` |
| 排查"换跑法就变脸"（进程/哈希隔离） | `check_test_isolation.py` |
| 诊断跨语言串味 / 看管线状态 | `dump_pipeline_state.py` |
| 发布前本地排练 CI 全部门禁 | `ci_rehearsal.py` |
| 审计循环跑一轮（出候选、落账、自省） | `audit_cycle.py` |

## 命名约定（一眼看出工具性质）

| 前缀 | 语义 | 能否进 CI |
|---|---|---|
| `check_*` | **门禁式**：非零退出即失败 | 可以 |
| `scan_*` | **只报告**：出候选，不裁决 | 否（人判） |
| `*_coverage` / `*_probe` | **度量**：出数字/基线，`--compare` 增长即失败 | 可作 ratchet |
| `*_compare` | **对拍**：PRE vs POST | 否 |
| `*_sites` | **散点计量**：一处事实在几处登记 | 可作 ratchet |

## 按角色分组

### 1. 门禁与一致性

- `check_gate_efficacy.py` — 门禁有效性抽查（真实事故变异，期望门禁变红）。怀疑门禁失灵时。规程见 `docs/audit_system.md`（D5 维度）。
- `check_macro_coverage.py` — 宏位置透明性量化 + 失败面按 token 类型分布。动宏/预处理器路径时。见 `preprocessor/README.md`。
- `check_test_isolation.py` — 进程级隔离对照（每文件一进程 vs 单进程共享档；`--hashseed-scan N` 再换一维）。排查"换跑法就变脸"。见 `tests/README.md`。
- `check_platform_encoding.py` — **跨平台文本 I/O 与路径分隔符**门禁：E1 文本模式 `open`/`read_text` 无 `encoding`、E2 `subprocess` 文本模式无 `encoding`、E3 `str(路径)` 参与含分隔符判断、E4 路径 `.split(字面量分隔符)`。防假绿下限（扫描面 <100 文件直接失败）与 ALLOW 腐化检查（未命中即报）；`--selftest` 逐码自证。见 `docs/audit_dimensions.toml`（D9）。
- `check_coverage_delta.py` — 增量覆盖率（只看改动文件，几十秒）。大改收尾看新增行是否被覆盖。
- `ci_rehearsal.py` — **本地排练 `ci.yml` 全部门禁**，输出 PASS·FAIL·**SKIP** 矩阵；**SKIP 与「零步骤」都不算绿**（整体 INCOMPLETE，exit 2）。打 tag 或推送分支前。见 `policy/release-checklist.md` §1。

### 2. 审计循环（`docs/audit_system.md`）

- `audit_cycle.py` — 按维度注册表跑探针、落账（`--ledger`）、记人判结论（`--judgement`）与制度改进候选（`--retro`）。**只收集，不裁决**。
- `scan_redundant.py` — 冗余残留扫描：草稿/临时物、gitignored 大目录、**指向草稿区的悬空引用**。默认 dry-run；`--clean <kind> --yes` 才真删。见 `policy/doc-alignment.md`「删除判据」。
- `scan_short_dupes.py` — **短重复扫描**：函数体 token 相似度（默认 0.90 / 60 tok），扫描面**含 tools/ 与 policy/ 自身**——`structural_score` 的 CLONE 有 token 阈值，十几行整段复制落在盲区，实测工具层因此长出 1.00 相似度的两份 `_print_findings`。只报告。
- `scan_test_redundancy.py` — 测试同构冗余扫描（只报告）：同文件/同类内结构相同的测试组 → 参数化候选；标注是否被基线锚定。见 `AGENTS.md`「测试门禁 + 测后决策」。
- `scan_redundant_code.py` — **逐部件冗余代码扫描**（R1 零引用 / R2 未使用形参 / R3 纯转发；`linter,parser`）：逐条"删不删"由人判，**刻意保持项进 kept 基线** `baselines/redundant_code_kept.json`（键 `<relpath>::R码:符号`，值须有理由）。判定：新候选 / 基线条目消失 ⇒ exit 1；基线非空而当前 0 条 ⇒ exit 2（`_ratchet` 全量消失判据）。已接入 `ci_rehearsal` 与 CI。
- `affected_tests.py` — **动态测试入口**（日常快反馈档，2026-11-11 审查侧定）：按 `git diff HEAD` + 未跟踪文件对照 `tests/affected_map.toml` 选测试子集；无变化（HEAD+工作区+未跟踪+pytest 版本指纹一致）直接复用上次 exit code。**未知即全量**（未映射路径 / 策略层 core·analyzer·pipeline·policy·tools·tests/policy 一律回退全量），全量档永不缓存；每次打印并落账 `.scratch/gate/select.log`（selected/skipped/reasons）。**不决定** CI/发布：CI 与 `ci_rehearsal` 永远全量，CI 只跑 `--audit-map` 查映射表健康（路径存在 / 条目非空 / 目标存在）。用法：`python tools/affected_tests.py`（快反馈）/ `--dry-run` / `--full` / `--audit-map` / `--simulate-changed`。判据：`tests/policy/test_affected_map.py`。
- `structural_score.py` — 结构欠账分 S（复杂度/规模/重复三分量取超额量）；`--save` 写基线、`--compare` 新增即回归。见 `policy/structural_budget.md`。
- `feature_sites.py` — **功能散点计量**：按功能分族枚举实例，扫出"提及它的文件"并归类；`--save`/`--compare`。判保持记 `baselines/feature_sites_kept.json`、已收敛记 `baselines/feature_sites_converged.json`。见 `docs/gaps/gap-feature-scatter.md`。
- `config_sites.py` — **配置同步点位**：`list` 清单 / `check` 漂移哨兵 / `rename` 逐项替换。见 `policy/engine_config_sync.md`。
  > 与 `feature_sites` 的**划界**：`config_sites` 管"**配置键**在语言包里的同步点位"（含改名写回）；`feature_sites` 管"**功能**在插件/引擎/测试/文档里的登记散点"（含预算与判保持）。对象不同，不合并。
- `lang_penetration.py` — 语言知识渗透探针（**弱信号**）：硬信号=规则/节点名，弱信号=语言对象词作标识符（需人判）。见 `docs/gaps/gap-language-penetration.md`。
  > 与 `check_hardcode` R1–R6 的**划界**：门禁抓**硬约束**（可判定的字面量/路径/具体 token 名）；本工具补门禁**抓不到**的弱信号面，只出候选。

### 3. 度量与对照

- `ab_pipeline_compare.py` — PRE(`git archive HEAD`)/POST(工作树) 对拍：逐输入 diff 诊断/success/error/output；`--expect-changed 0` = 零用户可见变化。**只读**，不写工作树。
- `min_pack_probe.py` — 最小语言包探针（行为面基线）：换迷你包跑引擎测试，记录哪些测试仍绿；`--record` 写 `baselines/min_pack_baseline.json`。**强制串行**（并行结果随 worker 分配漂移）。`--compare` 严格比对：缺基线 / 口径不符 / 全量消失都 exit≠0（判据单一实现 `tools/_ratchet.py`，见 `policy/structural_budget.md`「全量消失判据」）。
- `c_acceptance.py` — C 包接受面扫描：45 条构造逐条试解析，报"进 AST / 空 AST / 词法抛错"。**空洞是无声的**。见 `docs/gaps/gap-language-pack-scope.md`。
- `render_coverage.py` — 渲染覆盖率盘点：哪些规则带 `layout`/`body`。引擎对无布局规则**静默输出空串**。见 `docs/gaps/gap-language-pack-scope.md`。
- `threshold_sweep.py` — **通用数值旋钮 sweep 量具**（只出原始表，不出结论）：`--runner module:function` 接任意旋钮/目标量；`--selftest` 证明表随旋钮变化；`--incremental` 用真实语料出增量闸门的原始表（片段=AST 所有带 span 节点，`--history N` 并入真实提交 diff 分位，多轮离散度）。外部性：语料分离由调用方保证、不输出阈值建议。见 `docs/gaps/gap-incremental-parse.md`「阈值 sweep」。
- `warm_cache_poc.py` — **块 4 前置 POC**（只测上限、不实现生产缓存）：冷跑 vs 同进程复用 `FileResult`（跳过 discover/parse）的 tv80 check 计时，判据 = 诊断码集合相等且热跑 < 冷跑 50%；**先烧 CPU 到频率稳态**（首跑 Boost 会假加速）。见 `docs/gaps/gap-semantic-performance.md`「块 4 POC」。

### 4. 诊断与实验

- `dump_pipeline_state.py` — 管线语言状态转储（共享条目/组件/当前语言；`--pre grammar/c4` 复现"同进程先跑过别的语言"）。诊断跨语言串味。
- `bifrost_probe/` — 外部审计 Bifrost 的有效性抽查探针（刻意含坏味，`bifrost scan tools/bifrost_probe` 应报 5 条）。见 `policy/bifrost_audit.md`。

### 5. 基线数据（`tools/baselines/`）

只读数据：由上述工具 `--save`/`--record` 生成，或按逐条裁定手维（`*_kept.json` 类）；
**不要在报告里随手改**——改动必须有对应裁定/理由，否则基线就成白名单：

| 文件 | 生成者 | 被谁守 |
|---|---|---|
| `structural_baseline.json` / `structural_kept.json` | `structural_score.py` | `tests/policy/test_structural_kept.py` |
| `feature_sites_baseline.json` / `_converged.json` / `_kept.json` | `feature_sites.py` | `tests/policy/test_feature_sites.py` |
| `min_pack_baseline.json` | `min_pack_probe.py --record` | `min_pack_probe.py`（比对即 exit 1；全量消失 exit 2） |
| `incremental_threshold_sweep.json` | `threshold_sweep.py --incremental --save` | `docs/gaps/gap-incremental-parse.md`（原始证据） |
| `redundant_code_kept.json` | 手维（D10 逐条裁定；刻意保持项） | `tests/policy/test_redundant_code_kept.py` 与 CI |

## 非本目录的按需门禁

- **fuzz 回馈链路**：`tests/fuzz/run_fuzz.py` 找、`tests/fuzz/shrink.py` 缩与沉淀、`tests/edge/run_edge.py` 门禁。见 `tests/fuzz/README.md`。
- 真实语料误报基线：`tests/e2e/eval_diag_baseline.py`（增长即失败）。
- 弱断言比例 ratchet：`tests/policy/test_assert_strength.py`。
- 外部审计 Bifrost（结构面信号）：`policy/bifrost_audit.md`。
