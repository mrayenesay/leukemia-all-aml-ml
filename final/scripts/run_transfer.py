"""Transfer between cohorts: tune on one whole cohort, test once on another.

Six directions between Golub (all 72), MILE and Andersson, three
representations (fixed, cohort z-score, within-sample rank), the four methods
with the frozen grids. See PROTOCOL.md, "Transfer between cohorts".

    python final/scripts/run_transfer.py
    python final/scripts/run_transfer.py --sources golub --methods enlr --n-subsets 20 --out <dir>
    python final/scripts/run_transfer.py --methods mlp ae --representations zscore
                                         # bonus B1 -> results/transfer_bonus/

Writes to final/results/transfer/: metrics.csv (one row per direction,
representation and method), predictions.csv, searches.csv (what the source
search chose), representation_tests.csv (paired bootstrap) and prevalence.csv.
Bonus methods are written to results/transfer_bonus/, with bonus_vs_main.csv:
each bonus model against EN-LR and SVM on the same representation (paired
bootstrap, Holm over these comparisons).
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import warnings
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import leukemia_final  # noqa: E402,F401
from leukemia.config import SEED  # noqa: E402
from sklearn.metrics import balanced_accuracy_score, roc_auc_score  # noqa: E402
from leukemia_final.evaluation import (_param_to_json, classification_metrics, decision_score,  # noqa: E402
                                       holm)
from leukemia_final.bonus import ALL_METHODS, BONUS  # noqa: E402
from leukemia_final.models import METHODS, make_search  # noqa: E402
from leukemia_final.paths import RESULTS  # noqa: E402
from leukemia_final.transfer import (COHORTS, N_SUBSETS, PROBABILISTIC, REPRESENTATIONS,  # noqa: E402
                                     GOLUB_DETAIL, boot_ci, boot_indices, calibration, load_common,
                                     paired_boot_diff, prevalence_subsets, represent, subset_size)


def lineage_errors(lin, y, pred) -> dict:
    if lin is None:
        return {}
    lin, y, pred = np.asarray(lin), np.asarray(y), np.asarray(pred)
    out = {}
    for tag in ("T", "B"):
        m = lin == tag
        out[f"err_{tag}_all"] = float((pred[m] != y[m]).mean()) if m.any() else np.nan
        out[f"n_{tag}_all"] = int(m.sum())
    return out


def prevalence_rows(model, Xt, yt, rep, full_pred, full_score, n, n_subsets, key):
    """Apply the trained model to class-mix subsets of the target."""
    rows = []
    for pi, r, idx in prevalence_subsets(yt, n, n_subsets=n_subsets):
        if rep == "zscore":  # the target statistics change with the subset
            Z = represent(Xt.iloc[idx], rep).to_numpy()
            pred, score = model.predict(Z), decision_score(model, Z)
        else:  # per-sample transforms: same predictions as on the whole target
            pred, score = full_pred[idx], full_score[idx]
        ys = yt[idx]
        rows.append({**key, "prevalence": pi, "repeat": r, "n": n,
                     "balanced_accuracy": balanced_accuracy_score(ys, pred),
                     "roc_auc": roc_auc_score(ys, score),
                     "frac_pred_aml": float(pred.mean()),
                     "sensitivity": float(pred[ys == 1].mean()),
                     "specificity": float(1 - pred[ys == 0].mean())})
    return rows


def summarise_prevalence(raw: pd.DataFrame) -> pd.DataFrame:
    keys = ["train", "test", "representation", "method", "prevalence", "n"]
    vals = ["balanced_accuracy", "roc_auc", "frac_pred_aml", "sensitivity", "specificity"]
    g = raw.groupby(keys)[vals]
    out = g.mean().add_suffix("_mean").join(g.quantile(0.025).add_suffix("_lo")) \
        .join(g.quantile(0.975).add_suffix("_hi"))
    return out.reset_index()


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--sources", nargs="+", choices=COHORTS, default=list(COHORTS))
    ap.add_argument("--representations", nargs="+", choices=REPRESENTATIONS, default=list(REPRESENTATIONS))
    ap.add_argument("--methods", nargs="+", choices=list(ALL_METHODS), default=list(METHODS),
                    help="main methods, or bonus methods only (default out: transfer_bonus/)")
    ap.add_argument("--n-subsets", type=int, default=N_SUBSETS, help="subsets per prevalence (0: skip)")
    ap.add_argument("--out", type=Path, default=None)
    args = ap.parse_args()
    bonus = [m in BONUS for m in args.methods]
    if any(bonus) and not all(bonus):
        ap.error("run the bonus methods separately from the main methods")
    bonus = all(bonus)
    if args.out is None:
        args.out = RESULTS / ("transfer_bonus" if bonus else "transfer")
    warnings.filterwarnings("ignore", message=".*max_iter was reached.*")
    warnings.filterwarnings("ignore", message=r"Features \[", category=UserWarning)
    warnings.filterwarnings("ignore", message="invalid value encountered in divide")
    args.out.mkdir(parents=True, exist_ok=True)

    data, common = load_common(detail="transfer study, bonus models: Golub as source and target"
                               if bonus else GOLUB_DETAIL)
    print(f"[transfer] {len(common)} common genes; " + ", ".join(
        f"{c}: {len(y)} ({int(y.sum())} AML)" for c, (_, y, _) in data.items()), flush=True)
    boots = {c: boot_indices(y.to_numpy()) for c, (_, y, _) in data.items()}

    metrics, preds, searches, prev = [], [], [], []

    # a bonus run keeps the other bonus methods' rows already in the folder
    old = {}
    if bonus:
        for name in ("metrics", "predictions", "searches", "prevalence", "bonus_vs_main"):
            f = args.out / f"{name}.csv"
            if f.exists():
                d = pd.read_csv(f, dtype={"sample": str} if name == "predictions" else None)
                col = "a" if name == "bonus_vs_main" else "method"
                old[name] = d[~d[col].isin(args.methods)]

    def with_old(name, new: pd.DataFrame) -> pd.DataFrame:
        return pd.concat([old[name], new], ignore_index=True) if name in old else new

    def save():
        with_old("metrics", pd.DataFrame(metrics)).to_csv(args.out / "metrics.csv", index=False)
        with_old("predictions", pd.DataFrame(preds)).to_csv(args.out / "predictions.csv", index=False)
        with_old("searches", pd.DataFrame(searches)).to_csv(args.out / "searches.csv", index=False)
        if prev:
            with_old("prevalence", summarise_prevalence(pd.DataFrame(prev))).to_csv(
                args.out / "prevalence.csv", index=False)

    for src in args.sources:
        Xs_raw, ys, _ = data[src]
        for rep in args.representations:
            Xs = represent(Xs_raw, rep).to_numpy()
            for key in args.methods:
                t0 = time.perf_counter()
                search = make_search(ALL_METHODS[key], SEED, cohort="transfer")
                search.fit(Xs, ys.to_numpy())
                model = search.best_estimator_
                fit_s = time.perf_counter() - t0
                searches.append({"train": src, "representation": rep, "method": key,
                                 "inner_balanced_accuracy": search.best_score_, "search_seconds": fit_s,
                                 "best_params": json.dumps(search.best_params_, default=_param_to_json)})
                for tgt in COHORTS:
                    if tgt == src:
                        continue
                    Xt_raw, yt_s, lin = data[tgt]
                    yt = yt_s.to_numpy()
                    Xt = represent(Xt_raw, rep).to_numpy()
                    pred, score = model.predict(Xt), decision_score(model, Xt)
                    row = {"train": src, "test": tgt, "representation": rep, "method": key,
                           "n_test": len(yt), **classification_metrics(yt, pred, score),
                           **boot_ci(yt, pred, score, boots[tgt]), **lineage_errors(lin, yt, pred)}
                    prob = model.predict_proba(Xt)[:, 1] if key in PROBABILISTIC or key in BONUS                         else None
                    if prob is not None:
                        row.update(calibration(yt, prob))
                    metrics.append(row)
                    preds += [{"train": src, "test": tgt, "representation": rep, "method": key,
                               "sample": s, "y": int(t), "pred": int(p), "score": float(sc),
                               "prob": float(pr) if prob is not None else np.nan}
                              for s, t, p, sc, pr in zip(Xt_raw.index, yt, pred, score,
                                                         prob if prob is not None else [None] * len(yt))]
                    if args.n_subsets:
                        prev += prevalence_rows(model, Xt_raw, yt, rep, pred, score,
                                                subset_size(yt), args.n_subsets,
                                                {"train": src, "test": tgt, "representation": rep,
                                                 "method": key})
                    print(f"[transfer] {src:9s} -> {tgt:9s} {rep:6s} {key:4s} "
                          f"BA {row['balanced_accuracy']:.3f} AUC {row['roc_auc']:.3f}", flush=True)
                print(f"[transfer] {src} {rep} {key}: search {fit_s:.0f}s", flush=True)
                save()

    # paired comparison of the representations within each direction and method
    P = pd.DataFrame(preds)
    tests = []
    for (src, tgt, key), g in P.groupby(["train", "test", "method"]):
        by = {r: d.set_index("sample").loc[data[tgt][0].index] for r, d in g.groupby("representation")}
        yt = data[tgt][1].to_numpy()
        for a, b in combinations([r for r in REPRESENTATIONS if r in by], 2):
            tests.append({"train": src, "test": tgt, "method": key, "a": a, "b": b,
                          **paired_boot_diff(yt, by[a]["pred"].to_numpy(), by[b]["pred"].to_numpy(),
                                             boots[tgt])})
    if tests:
        T = pd.DataFrame(tests)
        T["p_holm"] = holm(T["p"].tolist())  # over every comparison in the file
        T.to_csv(args.out / "representation_tests.csv", index=False)
    main_preds = RESULTS / "transfer" / "predictions.csv"
    if bonus and main_preds.exists():
        Q = pd.read_csv(main_preds, dtype={"sample": str})  # ids compared as text
        cmp = []
        for (src, tgt, rep, key), g in P.groupby(["train", "test", "representation", "method"]):
            order = data[tgt][0].index.astype(str)
            a = g.assign(sample=g["sample"].astype(str)).set_index("sample").loc[order, "pred"].to_numpy()
            for ref in ("enlr", "svm"):
                r = Q[(Q.train == src) & (Q.test == tgt) & (Q.representation == rep) & (Q.method == ref)]
                if len(r):
                    b = r.set_index("sample").loc[order, "pred"].to_numpy()
                    cmp.append({"train": src, "test": tgt, "representation": rep, "a": key, "b": ref,
                                **paired_boot_diff(data[tgt][1].to_numpy(), a, b, boots[tgt])})
        if cmp:
            C = with_old("bonus_vs_main", pd.DataFrame(cmp))
            C["p_holm"] = holm(C["p"].tolist())  # over every bonus comparison in the file
            C.to_csv(args.out / "bonus_vs_main.csv", index=False)
            print(C.round(3).to_string(index=False))
    save()
    M = pd.DataFrame(metrics)
    print(M.pivot_table(index=["train", "test"], columns=["method", "representation"],
                        values="balanced_accuracy").round(3).to_string())
    print(f"[transfer] wrote {args.out}")


if __name__ == "__main__":
    main()
