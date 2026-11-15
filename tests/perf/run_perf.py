"""tests/perf/run_perf.py — 0.1.5 块 1：性能基线 + ratchet（本地/夜间）。

口径（`tests/perf/README.md` 有完整说明）：
- 场景 = 真实用户路径（check / format），输入 = 仓内真实语料，**不造微基准**；
- 每次运行同时测一个**校准微基准**，场景耗时记为 `ratio = 场景秒 / 校准秒`
  ——以 ratio 立基线，跨机器可比（硬件/解释器整体快慢被约掉）；
- 每个场景 1 次预热 + 3 次测量；**ratchet 用最快一次（best）**（瞬时负载尖峰只抬中位、
  不动最快值；真回归会抬高全部样本），中位仅展示；录制基线 CV >20% 仅告警（best 指标），
  >50% 拒绝（环境失控而非场景噪声）；
- `--compare` 的指标：**同机（python/platform/cpu 完全一致）用绝对 best 秒**（短场景的
  ratio 会被校准噪声放大，实测 crc32 ±19%）；**跨机用 best ratio**；
  场景集合变化 / 指标劣化 >10% ⇒ exit 1；单次超阈值先**复测**一次，仍红才算回归；
  基线缺失/结构不合法 ⇒ exit 2；本次测量 CV >10% 只告警。

用法：
    python tests/perf/run_perf.py --save          # 录制/更新基线（需稳定）
    python tests/perf/run_perf.py --compare       # 与基线比（ratchet；夜间/本地）
    python tests/perf/run_perf.py --check-baseline  # 只校验基线文件（秒级）
    python tests/perf/run_perf.py --list-scenarios
Doc: tests/perf/README.md
"""
from __future__ import annotations

import argparse
import json
import platform
import statistics
import subprocess
import sys
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_REPO_ROOT = str(ROOT)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)
from core.console import ensure_utf8_stdio  # noqa: E402 — 路径引导之后才可 import

ensure_utf8_stdio()

BASELINE = ROOT / "tools" / "baselines" / "perf_baseline.json"
TOLERANCE = 0.10
CV_LIMIT = 0.20  # 短场景（crc32 ~3.4s）实测 run 内抖动可达 ~15%；best 指标另抗尖峰
CV_HARD_LIMIT = 0.50  # 超过它说明环境失控（不是场景本身噪声），拒绝录基线
SCHEMA = 2
CALIBRATION_ITERS = 3_000_000
_CORPUS = ROOT / "tests" / "e2e" / "samples"


@dataclass(frozen=True)
class Scenario:
    """一个性能场景：真实入口 + 真实语料。"""

    name: str
    kind: str  # "check" | "format"
    path: Path
    rules_dir: str = "grammar/verilog"
    include_dirs: tuple[Path, ...] = ()
    # 短/易抖场景加采样次数（ratchet 用 best，更多样本让 best 更稳）。
    reps: int = 3
    # 只展示、不参与 ratchet 的场景（如 format 的真实 CLI 子进程计时在 Windows
    # 上 run 间抖动可达 ±16%，会把噪声报成回归；parse/render 路径已由 check 场景守）。
    ratchet: bool = True


SCENARIOS: tuple[Scenario, ...] = (
    Scenario("tv80_check", "check", _CORPUS / "real" / "ref" / "ref_tv80_core.v"),
    Scenario("picorv32_check", "check", _CORPUS / "real" / "ref" / "ref_picorv32.v"),
    Scenario(
        "tv80_format", "format", _CORPUS / "real" / "ref" / "ref_tv80_core.v",
        reps=5, ratchet=False,
    ),
    Scenario(
        "crc32_check",
        "check",
        _CORPUS / "real_c_ref" / "ref" / "crc32.c",
        rules_dir="grammar/c",
        include_dirs=(
            _CORPUS / "real_c_ref" / "ref",
            _CORPUS / "real_c_ref" / "stubs",
        ),
        reps=5,
    ),
)


def _calibration_work() -> float:
    """固定浮点/整数混合循环（约 0.2s）；只用于归一化，不含被测代码。"""
    acc = 0
    for i in range(CALIBRATION_ITERS):
        acc = (acc + i * 2654435761) & 0xFFFFFFFF
    return float(acc)


def _time_calibration() -> float:
    started = time.perf_counter()
    _calibration_work()
    return time.perf_counter() - started


def _time_once(scenario: Scenario) -> float:
    """单次场景耗时（秒）；check 走 ProjectChecker，format 走真实 CLI 子进程。"""
    if scenario.kind == "check":
        from analyzer.checker import ProjectChecker

        checker = ProjectChecker(
            rules_dir=scenario.rules_dir,
            ext_dirs=None if scenario.include_dirs else [],
            include_dirs=[str(path) for path in scenario.include_dirs] or None,
        )
        started = time.perf_counter()
        checker.check([str(scenario.path)])
        return time.perf_counter() - started
    started = time.perf_counter()
    subprocess.run(
        [sys.executable, str(ROOT / "main.py"), "format", str(scenario.path)],
        cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False,
    )
    return time.perf_counter() - started


def _cv(samples: list[float]) -> float:
    """样本变异系数（标准差/均值）；样本不足 2 个 → 1.0（视为不稳定）。"""
    if len(samples) < 2:
        return 1.0
    mean = statistics.mean(samples)
    return statistics.pstdev(samples) / mean if mean else 1.0


def measure_calibration(reps: int = 5) -> float:
    """校准微基准：先 2 次预热（解释器自适应特化/缓存），再取 reps 中位。

    关键：**整轮只测一次**，所有场景共用一个校准值——逐场景重测会把
    "循环冷/热" 混进 ratio（实测：逐场景校准导致同轮 ratio 漂移 30–50%）。
    """
    for _ in range(2):
        _calibration_work()
    return statistics.median([_time_calibration() for _ in range(reps)])


def measure_scenario(scenario: Scenario, reps: int, calibration: float) -> dict:
    """1 次预热 + max(reps, scenario.reps) 次测量 → 秒/ratio/best/cv。"""
    _time_once(scenario)  # 预热（文件缓存/模块导入不污染中位数）
    effective = max(reps, scenario.reps)
    samples = [_time_once(scenario) for _ in range(effective)]
    median = statistics.median(samples)
    best = min(samples)
    return {
        "seconds": round(median, 3),
        "ratio": round(median / calibration, 2) if calibration else 0.0,
        # best（最快一次）用于 ratchet：同机瞬时负载尖峰只抬高中位、不动最快值；
        # 真回归会抬高所有样本（含最快值）。median 仅展示用。
        "best_seconds": round(best, 3),
        "best_ratio": round(best / calibration, 2) if calibration else 0.0,
        "cv": round(_cv(samples), 3),
        "source_bytes": scenario.path.stat().st_size,
    }


def measure_selected(names: set[str], reps: int = 3) -> dict[str, dict]:
    """只测指定场景（违规复测用）；校准与正式轮同法（一次 + 2 次预热 + reps 中位）。"""
    calibration = measure_calibration()
    return {
        scenario.name: measure_scenario(scenario, reps, calibration)
        for scenario in SCENARIOS
        if scenario.name in names
    }


def measure_all(reps: int = 3) -> dict[str, dict]:
    return measure_selected({scenario.name for scenario in SCENARIOS}, reps)


def _machine() -> dict:
    return {
        "python": platform.python_version(),
        "platform": platform.platform(),
        "cpu": platform.processor() or platform.machine(),
    }


def load_baseline(path: Path = BASELINE) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def expected_names() -> set[str]:
    return {scenario.name for scenario in SCENARIOS}


def validate_baseline(data: dict) -> list[str]:
    """基线结构/场景集完整性校验（--check-baseline 与 policy 测试共用）。"""
    errors: list[str] = []
    if data.get("schema") != SCHEMA:
        errors.append(f"schema={data.get('schema')} != {SCHEMA}")
    scenarios = data.get("scenarios")
    if not isinstance(scenarios, dict) or not scenarios:
        return errors + ["scenarios 缺失或为空"]
    names = set(scenarios)
    if names != expected_names():
        errors.append(f"场景集不一致：基线={sorted(names)} / 代码={sorted(expected_names())}")
    for name, entry in scenarios.items():
        if not isinstance(entry, dict):
            errors.append(f"{name}: 条目非对象")
            continue
        for key in ("ratio", "best_ratio", "best_seconds"):
            value = entry.get(key)
            if not isinstance(value, (int, float)) or value <= 0:
                errors.append(f"{name}: {key} 非法（{value!r}）")
    return errors


def uses_absolute_metric(baseline: dict, machine: dict) -> bool:
    """同机（python/platform/cpu 完全一致）⇒ 用**绝对秒**对比；跨机 ⇒ 用 ratio。

    原因（2026-11-15 实测）：校准 ratio 对短场景（crc32 3.4s）的 run 间漂移可到
    ±19%，而同机绝对秒只差 ~2%——短场景的 ratio 是被校准值放大的噪声。
    跨机时绝对秒不可比，才退回归一化 ratio。
    """
    return baseline.get("machine") == machine


def compare_ratios(
    current: dict[str, float], baseline: dict[str, float], tolerance: float = TOLERANCE
) -> list[str]:
    """指标表（ratio 或绝对秒）对比 → 违规列表（空 = 通过）。纯函数，便于单测。"""
    violations: list[str] = []
    for name in sorted(set(baseline) - set(current)):
        violations.append(f"{name}: 基线条目在本次运行中消失（场景被删/失败）")
    for name in sorted(set(current) - set(baseline)):
        violations.append(f"{name}: 新增场景未入基线（先 --save 或删场景）")
    for name in sorted(set(current) & set(baseline)):
        base = baseline[name]
        now = current[name]
        if base <= 0:
            violations.append(f"{name}: 基线值非法（{base}）")
            continue
        limit = base * (1.0 + tolerance)
        if now > limit:
            violations.append(
                f"{name}: 劣化 {(now / base - 1) * 100:.1f}% "
                f"(基线 {base:.2f} → 本次 {now:.2f}，阈值 {tolerance * 100:.0f}%)"
            )
    return violations


def _print_table(
    measured: dict[str, dict],
    baseline: dict[str, dict] | None = None,
    *,
    metric: str = "ratio",
) -> None:
    label = "best秒" if metric == "best_seconds" else "best_ratio"
    print(f"{'场景':<18}{'秒':>9}{'ratio':>10}{'CV':>8}" + (f"  基线{label}  变化" if baseline else ""))
    for name, entry in measured.items():
        line = f"{name:<18}{entry['best_seconds']:>9.2f}{entry['best_ratio']:>10.2f}{entry['cv']:>8.2f}"
        if baseline:
            base = float(baseline[name][metric]) if name in baseline else 0.0
            now = float(entry[metric])
            change = (now / base - 1) * 100 if base else 0.0
            line += f"{base:>11.2f}{change:>+9.1f}%"
        print(line)


def _save(args: argparse.Namespace) -> int:
    measured = measure_all(args.reps)
    unstable = [name for name, entry in measured.items() if entry["cv"] > CV_LIMIT]
    if unstable:
        print(f"[warn] 本次 CV > {CV_LIMIT:.0%}：{unstable}（ratchet 用 best，仍可录）")
    hard_noise = [name for name, entry in measured.items() if entry["cv"] > CV_HARD_LIMIT]
    if hard_noise:
        print(f"[FAIL] 测量极不稳定（CV > {CV_HARD_LIMIT:.0%}）：{hard_noise}；先稳定环境再 --save")
        return 2
    payload = {
        "schema": SCHEMA,
        "recorded_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "tolerance": TOLERANCE,
        "cv_limit": CV_LIMIT,
        "cv_hard_limit": CV_HARD_LIMIT,
        "reps": args.reps,
        "calibration_iters": CALIBRATION_ITERS,
        "machine": _machine(),
        "scenarios": measured,
    }
    args.baseline.write_text(
        json.dumps(payload, ensure_ascii=False, indent=1) + "\n",
        encoding="utf-8",
        newline="\n",  # 基线是跟踪文件：必须纯 LF（D9 EOL 门禁）
    )
    _print_table(measured)
    print(f"[saved] {args.baseline}")
    return 0


def _compare(args: argparse.Namespace) -> int:
    if not args.baseline.is_file():
        print(f"[FAIL] 基线不存在：{args.baseline}（先 --save）")
        return 2
    baseline = load_baseline(args.baseline)
    errors = validate_baseline(baseline)
    if errors:
        for error in errors:
            print(f"[FAIL] {error}")
        return 2
    measured = measure_all(args.reps)
    unstable = [name for name, entry in measured.items() if entry["cv"] > CV_LIMIT]
    if unstable:
        print(f"[warn] 本次测量 CV > {CV_LIMIT:.0%}：{unstable}（median 仍用于对比）")
    baseline_scenarios = baseline["scenarios"]
    same_machine = uses_absolute_metric(baseline, _machine())
    # 同机用 best_seconds（抗瞬时负载）；跨机用 best_ratio（归一化）。
    metric = "best_seconds" if same_machine else "best_ratio"
    ratchet_names = {scenario.name for scenario in SCENARIOS if scenario.ratchet}
    info_names = sorted(set(baseline_scenarios) - ratchet_names)
    if info_names:
        print(f"[info] 只展示、不参与 ratchet：{info_names}")
    print(f"[metric] {'同机 → 绝对秒（短场景 ratio 会被校准噪声放大）' if same_machine else '跨机 → 校准归一化 ratio'}")
    _print_table(measured, baseline_scenarios, metric=metric)
    violations = compare_ratios(
        {name: float(entry[metric]) for name, entry in measured.items() if name in ratchet_names},
        {name: float(entry[metric]) for name, entry in baseline_scenarios.items() if name in ratchet_names},
    )
    if violations:
        # 单次超阈值先复测违规场景（同机计时会受瞬时负载影响；format CLI 场景
        # 实测有 ±17% 的一次性尖峰）。复测仍红才算真回归——判据不靠放宽阈值。
        bad = {v.split(":", 1)[0] for v in violations if "劣化" in v}
        if bad:
            print(f"[retry] 复测超阈值场景：{sorted(bad)}")
            measured.update(measure_selected(bad, args.reps))
            _print_table(measured, baseline_scenarios, metric=metric)
            violations = compare_ratios(
                {name: float(entry[metric]) for name, entry in measured.items()},
                {name: float(entry[metric]) for name, entry in baseline_scenarios.items()},
            )
            if not violations:
                print("[PASS] 复测后回落（首测瞬时噪声，指标仍在容差内）")
                return 0
    if violations:
        print("[FAIL] 性能 ratchet：")
        for violation in violations:
            print(f"  - {violation}")
        return 1
    print("[PASS] 性能基线：场景集一致，指标在容差内")
    return 0


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="run_perf", description=(__doc__ or "run_perf").splitlines()[0]
    )
    parser.add_argument("--save", action="store_true", help="录制/更新基线")
    parser.add_argument("--compare", action="store_true", help="与基线对比（ratchet）")
    parser.add_argument("--check-baseline", action="store_true", help="只校验基线文件")
    parser.add_argument("--list-scenarios", action="store_true", help="列出场景")
    parser.add_argument("--reps", type=int, default=3, help="每场景测量次数（默认 3）")
    parser.add_argument("--baseline", type=Path, default=BASELINE, help="基线路径")
    parser.add_argument("--json", action="store_true", help="输出机器可读结果")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = _parse_args(argv)
    if args.list_scenarios:
        for scenario in SCENARIOS:
            print(f"{scenario.name}\t{scenario.kind}\t{scenario.path}")
        return 0
    if args.check_baseline:
        if not args.baseline.is_file():
            print(f"[FAIL] 基线不存在：{args.baseline}")
            return 2
        errors = validate_baseline(load_baseline(args.baseline))
        for error in errors:
            print(f"[FAIL] {error}")
        print("[PASS] 基线结构/场景集完整" if not errors else f"[FAIL] {len(errors)} 项违规")
        return 0 if not errors else 2
    if args.save:
        return _save(args)
    if args.compare:
        return _compare(args)
    print("[FAIL] 需要 --save / --compare / --check-baseline / --list-scenarios 之一")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
