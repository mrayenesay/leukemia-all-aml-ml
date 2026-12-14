"""Within-cohort nested CV on MILE (GSE13159) and Andersson (GSE7186).

Same methods, frozen grids, outer folds and metrics as the Golub study; only
the cohort steps of the pipeline differ (``models.cohort_steps``). Neither
cohort has a locked part: the locked external sets are MILE stage 2
(GSE13164) and TARGET, used only in the transfer study.

    python final/scripts/run_cohort_cv.py --cohort andersson
    python final/scripts/run_cohort_cv.py --cohort mile --repeats 1
    python final/scripts/run_cohort_cv.py --cohort andersson --imputer knn --methods enlr svm
"""
from __future__ import annotations

import argparse
import sys
import warnings
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import leukemia_final  # noqa: E402,F401
from leukemia.config import CV_SEEDS  # noqa: E402
from leukemia.data import load_andersson, load_mile  # noqa: E402
from sklearn.impute import KNNImputer  # noqa: E402
from leukemia_final.bonus import ALL_METHODS, BONUS  # noqa: E402
from leukemia_final.evaluation import bonus_vs_main, run_and_save  # noqa: E402
from leukemia_final.models import METHODS  # noqa: E402
from leukemia_final.paths import RESULTS  # noqa: E402

LOADERS = {"mile": load_mile, "andersson": load_andersson}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--cohort", choices=list(LOADERS), required=True)
    ap.add_argument("--methods", nargs="+", choices=list(ALL_METHODS), default=list(METHODS),
                    help="main methods, or bonus methods only (written to <cohort>_bonus/)")
    ap.add_argument("--repeats", type=int, default=len(CV_SEEDS), choices=range(1, len(CV_SEEDS) + 1),
                    help="outer 5-fold repetitions (first seeds of CV_SEEDS)")
    ap.add_argument("--imputer", choices=["median", "knn"], default="median",
                    help="knn: k-NN imputation (k=5) instead of the median (ablation)")
    ap.add_argument("--cache", action="store_true",
                    help="cache pipeline transformers within each outer fold (same results, "
                         "faster when imputation is expensive)")
    args = ap.parse_args()
    warnings.filterwarnings("ignore", message=".*max_iter was reached.*")
    bonus = [m in BONUS for m in args.methods]
    if any(bonus) and not all(bonus):
        ap.error("run the bonus methods separately from the main methods")
    ds = LOADERS[args.cohort]()
    name = args.cohort if args.imputer == "median" else f"{args.cohort}_knn"
    out = RESULTS / "cohort_cv" / (f"{name}_bonus" if all(bonus) else name)
    out.mkdir(parents=True, exist_ok=True)
    seeds = CV_SEEDS[:args.repeats]
    print(f"[cv] {ds.name}: {ds.X.shape[0]} samples ({int(ds.y.sum())} AML), "
          f"{ds.X.shape[1]} features, seeds {seeds}", flush=True)
    extra = {"impute": KNNImputer(n_neighbors=5)} if args.imputer == "knn" else None
    run_and_save(ds.X, ds.y, args.methods, out, seeds=seeds, cohort=args.cohort, extra_params=extra,
                 cache=args.cache, keep_other_methods=all(bonus))
    main_dir = RESULTS / "cohort_cv" / name
    if all(bonus) and (main_dir / "folds.csv").exists():
        cmp = bonus_vs_main(main_dir, out)
        cmp.to_csv(out / "bonus_vs_main.csv", index=False)
        print(cmp.round(3).to_string(index=False))
    print(f"[cv] wrote {out.relative_to(RESULTS.parents[1])}")


if __name__ == "__main__":
    main()
