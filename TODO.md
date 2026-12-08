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

## 三、README demo（对外首屏）

### 3.1 演示动图（`expand` 单命令）
- [ ] **录一条 ≤15s 的 `tpc expand` gif**：Arch 节点 + vhs，`scripts/demo/{demo.tape,render.sh}`
  入仓，产物进 `docs/assets/`；fixture 与 README 块同源（`docs/demo/type_ext.v`），画面只留
  shell、裸 PS1、相对文件名、`ttf-sarasa-gothic`。判据 = gif ≤0.6MB 且 `render.sh` 能重放同一
  序列；入仓须改 `.gitattributes`「本仓当前无二进制资产」一句。前置 = 作者在节点上
  `pacman -S vhs tmux ttf-sarasa-gothic`（sudo 要口令）。


