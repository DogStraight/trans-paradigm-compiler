# tests/perf — 性能基线 + ratchet（0.1.5 块 1）

> 目的：给 0.1.5 的性能优化块（语义层构建、增量 check）一个**可复核的度量底座**，
> 让"优化收益/回归"在仓内有唯一口径，而不是散落在 CHANGELOG 的一次性数字里。
> 口径来源：`docs/gaps/gap-semantic-performance.md`（2026-11-12 实测：check 的
> elaborate 占 42–61%、parse 23–39%，format 的 parse 约 86%）。

## 场景（真实入口 + 仓内真实语料）

| 场景 | 入口 | 语料 | ratchet |
|---|---|---|---|
| `tv80_check` | `ProjectChecker.check` | `tests/e2e/samples/real/ref/ref_tv80_core.v` | ✅ |
| `picorv32_check` | 同上 | `.../ref_picorv32.v` | ✅ |
| `tv80_format` | `python main.py format`（真实 CLI 子进程） | `ref_tv80_core.v` | 仅展示（子进程计时 Windows 上 ±16% 抖动） |
| `crc32_check` | `ProjectChecker.check`（`grammar/c` + 语料 include 面） | `tests/e2e/samples/real_c_ref/ref/crc32.c` | ✅ |

## 为什么会跨机器可比

每次运行同时测一个**校准微基准**（`_calibration_work`，固定循环），场景记录
`ratio = 场景秒 / 校准秒`；基线存 ratio 而不是绝对秒。硬件/解释器整体快慢被约掉，
夜间 ubuntu runner 与本地机器可同一套阈值比较（仍以本地为权威复核）。

## 判据（ratchet）

- `--save`：每场景 1 次预热 + `--reps`（默认 3）；**ratchet 指标 = 最快一次（best）**，
  中位数仅展示；**CV >20% 仅告警（ratchet 用 best），>50% 拒绝录制**（说明环境失控，
  不是场景噪声；短场景 crc32 ~3.4s 实测 run 内抖动 ~15%）。
- `--compare`（夜间 + 本地）：
  - **同机**（baseline 的 python/platform/cpu 完全一致）→ 用**绝对 best 秒**对比；
    **跨机** → 用 `best_ratio`（校准归一化）。短场景 ratio 会被校准噪声放大（实测 crc32
    ±19%），故同机不绕 ratio。
  - 场景集合变化（新增/消失）⇒ **exit 1**；指标劣化 >10% ⇒ **先复测该场景**，仍红才算
    **exit 1**（瞬时负载尖峰不误杀；判据不靠放宽阈值）。
  - 基线缺失/结构不合法 ⇒ **exit 2**；本次 CV >10% 只告警。
- 优化变快不红（ratchet 只防回归）；场景增删必须同一次提交改基线。
- **不放进 PR CI**（计时噪声会假红）；入口在 `.github/workflows/nightly.yml`，本地发布前/
  性能块收口手动跑。

## 命令

```powershell
python tests/perf/run_perf.py --list-scenarios
python tests/perf/run_perf.py --save            # 录制/更新基线（要求稳定；约 3–4 分钟）
python tests/perf/run_perf.py --compare         # ratchet（约 3–4 分钟）
python tests/perf/run_perf.py --check-baseline  # 只校验基线结构（秒级）
```

基线：`tools/baselines/perf_baseline.json`（含 machine/python 信息、tolerance、CV 上限）。
本地基线以本机录制为准；夜间 runner 若非基线机器，比较仍按 ratio 口径执行。

## 关联

- `docs/gaps/gap-semantic-performance.md`（为什么是这些场景/占比）
- `PROGRESS.md` 0.1.5 块 1；`tests/policy/test_perf_baseline.py`（结构/比较逻辑判据）
- 性能块 2/3 的收益直接看本档 `--compare` 表的 ratio 变化（**改前红 → 改后绿**）
