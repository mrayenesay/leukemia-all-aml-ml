"""Leakage experiment (contribution K1 of the interim plan).

How much do two common shortcuts inflate the balanced accuracy (BA) of the
same model on the Golub data?

proper              gene selection and tuning inside nested CV (the protocol)
selection_outside   top genes ranked with *all* labels before CV, tuning nested
tuning_outside      selection inside, but the hyperparameters are chosen on the
                    same outer folds that are reported (no inner loop)
both                both shortcuts

Each protocol is run on the real labels (5 seeds) and on permuted labels
(no real signal, so an honest protocol must give BA near 0.5).

Model: linear SVM over the registered C and k grid. The registered SVM search
picked the linear kernel in all 25 outer folds of the dev38 run, so the RBF
part is left out here to save time; nothing else is changed.

    python final/scripts/run_leakage.py                 # dev38
    python final/scripts/run_leakage.py --n-perm 20     # quicker
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.feature_selection import f_classif
from sklearn.model_selection import GridSearchCV, StratifiedKFold
from sklearn.svm import SVC

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import leukemia_final  # noqa: E402,F401
from leukemia.config import CV_SEEDS, SEED  # noqa: E402
from leukemia.preprocessing import Clipper, FoldChangeFilter  # noqa: E402
from leukemia_final.evaluation import corrected_ci, nested_cv  # noqa: E402
from leukemia_final.lock import MODES, golub  # noqa: E402
from leukemia_final.models import C_SVM_INTERIM, K_GRID_INTERIM, METHODS, build_pipeline  # noqa: E402
from leukemia_final.paths import RESULTS  # noqa: E402

# run before the protocol was frozen: the registered (interim) linear SVM grid
GRID = {"clf__C": C_SVM_INTERIM, "select__k": K_GRID_INTERIM}
N_PRESELECT = max(K_GRID_INTERIM)  # genes kept by the leaky pre-selection
PROTOCOLS = ("proper", "selection_outside", "tuning_outside", "both")


def _svm_pipe():
    return build_pipeline(SVC(kernel="linear", class_weight="balanced"))


def preselect(X: pd.DataFrame, y: np.ndarray) -> pd.DataFrame:
    """The leak: rank genes by F statistic using every sample's label."""
    Z = Clipper().fit_transform(X)
    keep = FoldChangeFilter().fit(Z).support_
    F, _ = f_classif(np.log2(Z[:, keep]), y)
    cols = X.columns[keep][np.argsort(np.nan_to_num(F))[::-1][:N_PRESELECT]]
    return X[cols]


def nested(X, y, seeds):
    def search_fn(seed):
        return GridSearchCV(_svm_pipe(), GRID, scoring="balanced_accuracy",
                            cv=StratifiedKFold(5, shuffle=True, random_state=seed), n_jobs=-1)
    f, _ = nested_cv(X, pd.Series(y, index=X.index), METHODS["svm"], seeds=seeds,
                     search_fn=search_fn)
    return f[["seed", "fold", "balanced_accuracy", "roc_auc"]]


def flat(X, y, seeds):
    """Pick the configuration with the best outer-fold mean and report it."""
    rows = []
    for seed in seeds:
        gs = GridSearchCV(_svm_pipe(), GRID, cv=StratifiedKFold(5, shuffle=True, random_state=seed),
                          scoring={"ba": "balanced_accuracy", "auc": "roc_auc"}, refit=False,
                          n_jobs=-1).fit(X.to_numpy(float), y)
        r = gs.cv_results_
        best = int(np.argmin(r["rank_test_ba"]))
        rows += [{"seed": seed, "fold": f, "balanced_accuracy": r[f"split{f}_test_ba"][best],
                  "roc_auc": r[f"split{f}_test_auc"][best]} for f in range(5)]
    return pd.DataFrame(rows)


def run(X: pd.DataFrame, y: np.ndarray, protocol: str, seeds) -> pd.DataFrame:
    if protocol in ("selection_outside", "both"):
        X = preselect(X, y)
    return (nested if protocol in ("proper", "selection_outside") else flat)(X, y, seeds)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mode", choices=MODES, default="dev38")
    ap.add_argument("--n-perm", type=int, default=200)
    ap.add_argument("--open-locked-test", action="store_true")
    args = ap.parse_args()
    warnings.filterwarnings("ignore", message=".*are constant.*")
    _, X, y = golub(args.mode, args.open_locked_test, "run_leakage.py", {"n_perm": args.n_perm})
    y = y.to_numpy()
    out = RESULTS / "leakage" / args.mode
    out.mkdir(parents=True, exist_ok=True)

    real = []
    for p in PROTOCOLS:
        t0 = time.perf_counter()
        r = run(X, y, p, CV_SEEDS).assign(protocol=p)
        real.append(r)
        print(f"[leak] real  {p:18s} BA {r['balanced_accuracy'].mean():.3f} "
              f"AUC {r['roc_auc'].mean():.3f} ({time.perf_counter() - t0:.0f}s)", flush=True)
    real = pd.concat(real)
    real.to_csv(out / "real_labels.csv", index=False)

    rng = np.random.default_rng(SEED)
    perms = [rng.permutation(y) for _ in range(args.n_perm)]
    perm = []
    for p in PROTOCOLS:
        t0 = time.perf_counter()
        for i, yp in enumerate(perms):  # same permutations for every protocol
            r = run(X, yp, p, (SEED,))
            perm.append({"protocol": p, "perm": i, "balanced_accuracy": r["balanced_accuracy"].mean(),
                         "roc_auc": r["roc_auc"].mean()})
        ba = [d["balanced_accuracy"] for d in perm if d["protocol"] == p]
        print(f"[leak] perm  {p:18s} BA {np.mean(ba):.3f} (95th pct {np.percentile(ba, 95):.3f}) "
              f"({time.perf_counter() - t0:.0f}s)", flush=True)
    perm = pd.DataFrame(perm)
    perm.to_csv(out / "permuted_labels.csv", index=False)

    summary = {}
    for p in PROTOCOLS:
        pb = perm.loc[perm.protocol == p, "balanced_accuracy"].to_numpy()
        summary[p] = {"real_ba": corrected_ci(real.loc[real.protocol == p, "balanced_accuracy"]),
                      "real_auc": corrected_ci(real.loc[real.protocol == p, "roc_auc"]),
                      "perm_ba_mean": float(pb.mean()), "perm_ba_sd": float(pb.std(ddof=1)),
                      "perm_ba_p95": float(np.percentile(pb, 95)), "n_perm": len(pb)}
    (out / "summary.json").write_text(json.dumps(summary, indent=1))
    print(f"[leak] wrote {out.relative_to(RESULTS.parents[1])}")


if __name__ == "__main__":
    main()
