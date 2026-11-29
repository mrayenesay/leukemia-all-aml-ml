"""Ablations and hyperparameter sensitivity on Golub (guide 5.V, 6.1, 6.8).

kcurve          number of selected genes k fixed at each value of K_CURVE,
                the other hyperparameters tuned as registered (nested CV)
preprocessing   one change at a time from the default pipeline:
                no fold-change filter, variance top-2000 instead of it,
                min-max or no scaling, PCA instead of SelectKBest
sensitivity     inner-CV balanced accuracy over the registered grid
                (descriptive, repeated 5x5 CV on the development samples)

Golub has no missing values, so imputation choices are compared on Andersson.
For RF the k curve uses 300 trees only (cost); the full RF grid is unchanged.

    python final/scripts/run_ablation.py                      # dev38, all parts
    python final/scripts/run_ablation.py --parts kcurve
"""
from __future__ import annotations

import argparse
import sys
import time
import warnings
from pathlib import Path

import pandas as pd
from sklearn.decomposition import PCA
from sklearn.feature_selection import SelectKBest, f_classif
from sklearn.impute import SimpleImputer
from sklearn.model_selection import GridSearchCV, RepeatedStratifiedKFold, StratifiedKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import MinMaxScaler, StandardScaler

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import leukemia_final  # noqa: E402,F401
from leukemia.config import SEED  # noqa: E402
from leukemia.preprocessing import Clipper, FoldChangeFilter, Log2, VarianceTopK  # noqa: E402
from leukemia_final.evaluation import corrected_ci, nested_cv  # noqa: E402
from leukemia_final.lock import MODES, golub  # noqa: E402
from leukemia_final.models import METHODS, build_pipeline  # noqa: E402
from leukemia_final.paths import RESULTS  # noqa: E402

K_CURVE = [5, 10, 20, 50, 100, 200, 500, 1000, 2000, "all"]
PCA_GRID = [2, 5, 10, 20]
VARIANTS = ("default", "no_filter", "variance_2000", "minmax", "no_scaling", "pca")


def without_k(space):
    """Registered space with select__k removed (list of grids or one grid)."""
    if isinstance(space, list):
        return [without_k(s) for s in space]
    return {p: v for p, v in space.items() if p != "select__k"}


def grid_search(pipe, space, seed):
    return GridSearchCV(pipe, space, scoring="balanced_accuracy", n_jobs=-1,
                        cv=StratifiedKFold(5, shuffle=True, random_state=seed))


def summary_row(f, **keys):
    ba, auc = corrected_ci(f["balanced_accuracy"]), corrected_ci(f["roc_auc"])
    return {**keys, "ba_mean": ba["mean"], "ba_sd": ba["sd"], "ba_ci_lo": ba["ci_lo"],
            "ba_ci_hi": ba["ci_hi"], "auc_mean": auc["mean"], "auc_sd": auc["sd"]}


def kcurve(X, y, methods, out):
    rows, folds = [], []
    for key in methods:
        m = METHODS[key]
        space = without_k(m.space)
        if key == "rf":
            space = {**space, "clf__n_estimators": [300]}
        for k in K_CURVE:
            def search_fn(seed, m=m, k=k, space=space):
                return grid_search(build_pipeline(m.make()).set_params(select__k=k), space, seed)
            t0 = time.perf_counter()
            f, _ = nested_cv(X, y, m, search_fn=search_fn, tag=key)
            folds.append(f.assign(k=str(k)))
            rows.append(summary_row(f, method=key, k=str(k), seconds=time.perf_counter() - t0))
            print(f"[kcurve] {key:5s} k={k!s:5s} BA {rows[-1]['ba_mean']:.3f} "
                  f"AUC {rows[-1]['auc_mean']:.3f} ({rows[-1]['seconds']:.0f}s)", flush=True)
            pd.DataFrame(rows).to_csv(out / "kcurve.csv", index=False)
    pd.concat(folds).to_csv(out / "kcurve_folds.csv", index=False)


def variant_pipeline(clf, variant: str) -> Pipeline:
    steps = [("clip", Clipper())]
    if variant not in ("no_filter", "variance_2000"):
        steps.append(("fold", FoldChangeFilter()))
    steps.append(("log2", Log2()))
    if variant == "variance_2000":
        steps.append(("var", VarianceTopK(2000)))  # label-free, on the log scale
    steps.append(("impute", SimpleImputer(strategy="median")))
    scaler = {"minmax": MinMaxScaler(), "no_scaling": "passthrough"}.get(variant, StandardScaler())
    steps.append(("scale", scaler))
    if variant == "pca":
        steps.append(("select", PCA(random_state=SEED)))
    else:
        steps.append(("select", SelectKBest(f_classif)))
    steps.append(("clf", clf))
    return Pipeline(steps)


def preprocessing(X, y, methods, out):
    rows = []
    for key in methods:
        m = METHODS[key]
        for v in VARIANTS:
            space = m.space
            if v == "pca":
                pca = {"select__n_components": PCA_GRID}
                space = [{**s, **pca} for s in without_k(space)] if isinstance(space, list) \
                    else {**without_k(space), **pca}

            def search_fn(seed, m=m, v=v, space=space):
                return grid_search(variant_pipeline(m.make(), v), space, seed)
            t0 = time.perf_counter()
            f, _ = nested_cv(X, y, m, search_fn=search_fn, tag=key)
            rows.append(summary_row(f, method=key, variant=v, seconds=time.perf_counter() - t0))
            print(f"[prep] {key:5s} {v:14s} BA {rows[-1]['ba_mean']:.3f} "
                  f"AUC {rows[-1]['auc_mean']:.3f} ({rows[-1]['seconds']:.0f}s)", flush=True)
            pd.DataFrame(rows).to_csv(out / "preprocessing.csv", index=False)


def sensitivity(X, y, methods, out):
    cv = RepeatedStratifiedKFold(n_splits=5, n_repeats=5, random_state=SEED)
    for key in methods:
        m = METHODS[key]
        gs = GridSearchCV(build_pipeline(m.make()), m.space, scoring="balanced_accuracy",
                          cv=cv, n_jobs=-1, refit=False).fit(X.to_numpy(float), y.to_numpy())
        r = pd.DataFrame(gs.cv_results_)
        keep = [c for c in r.columns if c.startswith("param_")] + ["mean_test_score", "std_test_score"]
        r[keep].rename(columns=lambda c: c.replace("param_", "")).to_csv(
            out / f"sensitivity_{key}.csv", index=False)
        print(f"[sens] {key:5s} {len(r)} candidates, best inner BA {r.mean_test_score.max():.3f}",
              flush=True)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mode", choices=MODES, default="dev38")
    ap.add_argument("--parts", nargs="+", choices=["kcurve", "preprocessing", "sensitivity"],
                    default=["kcurve", "preprocessing", "sensitivity"])
    ap.add_argument("--methods", nargs="+", choices=list(METHODS), default=None)
    ap.add_argument("--open-locked-test", action="store_true")
    args = ap.parse_args()
    warnings.filterwarnings("ignore", message=".*max_iter was reached.*")
    # without the fold-change filter some clipped genes are constant in a fold;
    # f_classif then warns once per fit (harmless, their F score is NaN and ranks last)
    warnings.filterwarnings("ignore", message=r"Features \[", category=UserWarning)
    warnings.filterwarnings("ignore", message="invalid value encountered in divide")
    _, X, y = golub(args.mode, args.open_locked_test, "run_ablation.py", args.parts)
    out = RESULTS / "ablation" / args.mode
    out.mkdir(parents=True, exist_ok=True)
    if "kcurve" in args.parts:
        kcurve(X, y, args.methods or list(METHODS), out)
    if "preprocessing" in args.parts:  # scaling matters for the linear and kernel models
        preprocessing(X, y, args.methods or ["enlr", "svm"], out)
    if "sensitivity" in args.parts:  # RF uses random search, so no grid to plot
        sensitivity(X, y, args.methods or ["enlr", "svm"], out)
    print(f"[ablation] wrote {out.relative_to(RESULTS.parents[1])}")


if __name__ == "__main__":
    main()
