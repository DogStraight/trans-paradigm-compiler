"""warm_cache_poc.py — 块 4 前置 POC：同进程解析缓存上限（只测不改）。

问题：`PROGRESS.md`「待验证假设」记"同进程热缓存上限（评审实测 8.17→~1.7s）
值得立项前置 POC"——本工具只验证**上限是否存在**，不实现生产缓存：

  · 冷跑：正常 `ProjectChecker.check`（discover/parse + elaborate + analyze）；
  · 热跑：同一进程内用**内存 dict 复用 `FileResult`**（`FilePipeline.parse_file`
    返回缓存对象，跳过 discover/parse），elaborate/analyze 照常跑；
  · 判据：热跑诊断集合与冷跑**逐码相等** 且 best 热跑 < 冷跑 50%（否则上限
    不成立，块 4 应转语义失效模型或止损）。

⚠ **先烧 CPU 到稳态再测**（`--burn` 秒）：本机实测首跑会吃到 Boost（3.5s），
稳态后同一 check 是 9.5s——不烧会把"频率加速"误当"缓存加速"。口径同
`tests/perf/README.md`（校准归一化之外再加频率稳态）。

⚠ 本工具**不覆盖**缓存失效（编辑/切语言/配置变更）与 AST 复用安全性；
那正是块 4 的设计面，POC 只回答"值得不值得做"。

用法:
    python tools/warm_cache_poc.py                    # 默认 tv80
    python tools/warm_cache_poc.py --runs 4 --burn 6
    python tools/warm_cache_poc.py --ref <file>

退出码：0 = 上限成立（诊断相等且热跑 < 冷跑 50%）；1 = 不成立/诊断不一致。
"""

from __future__ import annotations

import argparse
import os
import sys
import time
from typing import Any

_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

_DEFAULT_REF = os.path.join(
    "tests", "e2e", "samples", "real", "ref", "ref_tv80_core.v"
)


def _burn_cpu(seconds: float) -> None:
    """空转烧 CPU，让频率进入稳态（避免首跑 Boost 造成假加速）。"""
    end = time.perf_counter() + seconds
    while time.perf_counter() < end:
        pass


def _codes(report: dict) -> tuple[str, ...]:
    """诊断码集合（排序去重；上限判据只关心"不丢不增"）。"""
    return tuple(
        sorted(
            {
                str(d.get("code"))
                for f in report.get("files", [])
                for d in f.get("semantic", [])
                if d.get("code")
            }
        )
    )


def _cached_pipeline(checker: Any) -> None:
    """给本 checker 的 FilePipeline 装内存缓存（POC 原型，不进生产）。"""
    pipe = checker._indexer._pipeline  # pyright: ignore[reportPrivateUsage]
    original = pipe.parse_file
    cache: dict[str, Any] = {}

    def parse_cached(path: str) -> Any:
        if path not in cache:
            cache[path] = original(path)
        return cache[path]

    pipe.parse_file = parse_cached  # type: ignore[method-assign]


def run(ref: str, runs: int, burn: float) -> int:
    from analyzer.checker import ProjectChecker

    if burn:
        _burn_cpu(burn)
    checker = ProjectChecker(rules_dir="grammar/verilog")
    _cached_pipeline(checker)

    cold = 0.0
    best_hot = float("inf")
    base: tuple[str, ...] | None = None
    for i in range(runs):
        start = time.perf_counter()
        report = checker.check(ref)
        elapsed = time.perf_counter() - start
        codes = _codes(report)
        if base is None:
            base = codes
            cold = elapsed
        elif elapsed < best_hot:
            best_hot = elapsed
        same = codes == base
        print(
            f"run{i}: {elapsed:7.3f}s  codes={len(codes)}  "
            f"same={same}  {'(cold)' if i == 0 else '(cached parse)'}"
        )
        if not same:
            print(
                f"[FAIL] 诊断集合变化：cold={base!r} now={codes!r}",
                file=sys.stderr,
            )
            return 1

    if runs < 2:
        print("[FAIL] 至少需要 2 次运行（冷 + 热）", file=sys.stderr)
        return 1
    ratio = best_hot / cold if cold else float("inf")
    print(
        f"\ncold={cold:.3f}s  best_hot={best_hot:.3f}s  "
        f"比率={ratio:.2f}（阈值 < 0.50）"
    )
    if ratio >= 0.5:
        print(
            "[FAIL] 解析缓存上限不成立（热跑未到冷跑 50%）：块 4 应改语义失效模型/止损",
            file=sys.stderr,
        )
        return 1
    print("[PASS] 解析缓存上限成立（诊断相等 + 热跑显著低于冷跑）")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="块 4 POC：同进程解析缓存上限")
    parser.add_argument("--ref", default=_DEFAULT_REF, help="入口文件（默认 tv80）")
    parser.add_argument("--runs", type=int, default=3, help="总运行次数（含冷跑）")
    parser.add_argument(
        "--burn", type=float, default=5.0, help="测量前烧 CPU 秒数（频率稳态）"
    )
    args = parser.parse_args(argv)
    return run(args.ref, args.runs, args.burn)


if __name__ == "__main__":
    raise SystemExit(main())
