"""Grid vs random vs Bayesian (Optuna TPE) hyperparameter search (guide 6.4).

Same nested CV and outer folds as run_golub_cv.py; only the inner search
changes. Grid is the registered grid (for RF the full grid instead of the
registered 20 random draws); random and TPE get the same budget of 30
candidates on the same ranges, sampled continuously.

    python final/scripts/run_search_comparison.py               # dev38, all methods
    python final/scripts/run_search_comparison.py --methods svm
"""
from __future__ import annotations

import argparse
import sys
import time
import warnings
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import leukemia_final  # noqa: E402,F401
from leukemia_final.evaluation import corrected_ci, nested_cv  # noqa: E402
from leukemia_final.lock import MODES, golub  # noqa: E402
from leukemia_final.models import METHODS  # noqa: E402
from leukemia_final.paths import RESULTS  # noqa: E402
from leukemia_final.search import make_search_by  # noqa: E402

KINDS = ("grid", "random", "tpe")


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mode", choices=MODES, default="dev38")
    ap.add_argument("--methods", nargs="+", choices=list(METHODS), default=list(METHODS))
    ap.add_argument("--kinds", nargs="+", choices=KINDS, default=list(KINDS))
    ap.add_argument("--open-locked-test", action="store_true")
    args = ap.parse_args()
    warnings.filterwarnings("ignore", message=".*max_iter was reached.*")
    _, X, y = golub(args.mode, args.open_locked_test, "run_search_comparison.py", args.methods)
    out = RESULTS / "search_comparison" / args.mode
    out.mkdir(parents=True, exist_ok=True)

    folds, rows = [], []
    for key in args.methods:
        m = METHODS[key]
        for kind in args.kinds:
            t0 = time.perf_counter()
            f, _ = nested_cv(X, y, m, search_fn=lambda seed, kind=kind, m=m: make_search_by(kind, m, seed),
                             tag=key)
            wall = time.perf_counter() - t0
            f = f.assign(search=kind)
            folds.append(f)
            ba, auc = corrected_ci(f["balanced_accuracy"]), corrected_ci(f["roc_auc"])
            rows.append({"method": key, "search": kind, "ba_mean": ba["mean"], "ba_sd": ba["sd"],
                         "ba_ci_lo": ba["ci_lo"], "ba_ci_hi": ba["ci_hi"], "auc_mean": auc["mean"],
                         "inner_ba_mean": f["inner_balanced_accuracy"].mean(),
                         "optimism": f["inner_balanced_accuracy"].mean() - ba["mean"],
                         "seconds": wall})
            print(f"[search] {key:5s} {kind:6s} BA {ba['mean']:.3f} inner {rows[-1]['inner_ba_mean']:.3f} "
                  f"AUC {auc['mean']:.3f} ({wall:.0f}s)", flush=True)
            pd.concat(folds).to_csv(out / "folds.csv", index=False)  # keep partial results
            pd.DataFrame(rows).to_csv(out / "summary.csv", index=False)
    print(pd.DataFrame(rows).round(3).to_string(index=False))
    print(f"[search] wrote {out.relative_to(RESULTS.parents[1])}")


if __name__ == "__main__":
    main()
