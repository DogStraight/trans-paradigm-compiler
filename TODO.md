# TODO（短期活跃待办）

> 只列**未完成**项，完成即删（历史在 git log + 测试断言，正文不复述）。
> 每项 ≤6 行 = 现状一句 + 判据/触发条件一句 + 链到 gap/机制文档。
> **归位**：能做的进「一/二/三」；**触发式、长期规划项进策略层（`docs/decisions/` 的策略型 ADR）**，
> 不占本档；同一问题只记一处（多处出现即合并）；完整论证在 `ROADMAP.md` / `docs/gaps/gap-*.md`。
> 容量上限由 `tests/policy/test_planning_doc_budget.py` 守（超限先删旧再进新）。

## 一、C 包缺陷（能做的）

### 1.2 渲染保真 / 注释归属（`gap-language-pack-scope.md`「已知偏差」）
- [ ] **注释簿记事务化 + 原子节点领取面**（#44 审计 B）：声明符优先交替回滚后，typedef 名后的
      注释（`extern T // c\nv;` 行尾、`extern\n// c\nT *p;` 独占行）可能被去重吞掉；试修
      （行尾台账/锚点集进快照）在 C 可行但触发 verilog 注释恢复回归（端口注释位置漂移），已
      回退。修法 = 事务化注释簿记 + `_claim_head_comments` 引入"节点可承载子节点"判据。
      触发 = 真实语料出现该形态；判据 = 两类最小复现注释不丢 + 幂等，且 verilog
      `test_comment_restore` 全绿。
- [ ] **#3 注释归属的 token 跨度判据**：注释落在**括号内首元素前**时被上提到括号外（`int f(\n// c\nint a)`
      → 注释落在 `f` 与 `(int a)` 之间）。成因 = `_lift_gap_comments` 项间窗口上界用"迭代**末行**"，
      跨度**内部**的注释被当"该元素之前"；**收紧窗口已验证不可行**（上界改迭代首行 → 6 处门禁红：
      端口表/具名端口/声明符表/case 项/真实语料无丢注释）。判据：判据改为**迭代 token 跨度**（跨度内 →
      归跨度内部消费方）后该形态归位，且上述 6 处门禁全绿。


## 二、策略层（不进本档）

> 触发式 / 长期规划项**不占待办队列**：结论（不做/暂缓/另立）、为什么现在不做、触发条件统一在
> `docs/decisions/` 的**策略型 ADR**（2026-10-17 定：长期项不列待办）。触发出现时按体量取回本档或
> `ROADMAP.md`；实现后删该 ADR 对应行（表空即删该 ADR）。


## 三、2026-12 调研落地（四件，已锁定；不再加项）

### 3.2 格式器 Cell/Table 语义（同档「三项落点」2）
- [ ] 现状：`column_align`/`inst_port` 是线级正则改名，`.clk_i  (clk_i  )` 在 `)` 前补 pad、`assign   wds =` 只对齐关键字列、
      `#( parameter … )` 与 `(` 粘连成 `)(`、`module bus_ctrl(` 丢空格。判据：四例对拍（astli 输出/无 pad）全绿 + `tests/languages/verilog` 不回归。

### 3.3 验证分层（同档「三项落点」3）
- [ ] 现状：check 插件各自遍历重算上下文。做法：规则加 `layer`（tree/design/built），pipeline 按启用集合裁剪；generate 未决降 warning。
      判据：只开 L1 规则时 check 不 elaborate（调用计数=0）+ Maybe 分支降级单测 + `pytest tests/engine/linter tests/languages/verilog` 绿。

### 3.4 模型协作面（同档「工作流面」三处）
- [ ] 现状：有流程技能、无「tpc 怎么用」技能；PROGRESS 无固定接手顺序；注释纪律缺一句。
      判据：`skills/tpc/SKILL.md` 与 `--help` 一致（脚本比对）、PROGRESS 顶部 5 行 resume、`policy/coding-style.md` 增一句；门禁 = check_doc_refs + 行数预算。
