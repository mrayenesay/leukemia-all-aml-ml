"""Which genes the elastic-net models use (guide 5, "Model interpretability").

For every outer fold of the main nested-CV runs the EN-LR pipeline is refitted
on that fold's training part with the hyperparameters its inner search chose
(read from folds.csv), so no new tuning is done. For each gene we record in how
many outer folds it entered the model and its mean standardised coefficient
(0 when absent; positive = higher in AML). Probes are mapped to gene symbols
with the GEO platform annotation.

    python final/scripts/run_interpretability.py

Writes results/interpretability/<cohort>_enlr_genes.csv and overlap.csv.
Golub uses all 72 samples (the all72 run), so the read is logged.
"""
from __future__ import annotations

import json
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd
from joblib import Parallel, delayed

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import leukemia_final  # noqa: E402,F401
from leukemia.data import load_andersson, load_mile, read_annot  # noqa: E402
from sklearn.model_selection import StratifiedKFold  # noqa: E402
from leukemia_final import lock  # noqa: E402
from leukemia_final.models import METHODS, build_pipeline  # noqa: E402
from leukemia_final.paths import RESULTS  # noqa: E402

PLATFORM = {"golub": "GPL80", "mile": "GPL570", "andersson": "GPL4861"}
FOLDS = {"golub": RESULTS / "golub_cv" / "all72", "mile": RESULTS / "cohort_cv" / "mile",
         "andersson": RESULTS / "cohort_cv" / "andersson"}
# AML-high genes that Golub et al. (1999) list among their 50 informative genes
# (text and Fig. 3B; checked in reports/literature/claim_audit.md, A55)
GOLUB_1999 = ["CST3", "ZYX", "CD33"]


def load(cohort: str):
    if cohort == "golub":
        _, X, y = lock.golub("all72", open_locked=True, script="run_interpretability.py",
                             detail="interpretability: EN-LR refitted per outer fold of all72")
        return X, y
    ds = {"mile": load_mile, "andersson": load_andersson}[cohort]()
    return ds.X, ds.y


def kept_names(pipe, names: np.ndarray) -> np.ndarray:
    """Feature names that reach the classifier."""
    for name, step in pipe.steps[:-1]:
        if hasattr(step, "support_"):
            names = names[step.support_]
        elif name == "impute":
            names = names[~np.isnan(step.statistics_)]  # all-missing columns are dropped
        elif name == "select":
            names = names[step.get_support()]
    return names


def one_fold(X, y, cohort, seed, fold, params):
    outer = StratifiedKFold(5, shuffle=True, random_state=seed)
    tr = list(outer.split(X, y))[fold][0]
    pipe = build_pipeline(METHODS["enlr"].make(), cohort).set_params(**params)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        pipe.fit(X[tr], y[tr])
    return kept_names(pipe, cols_global[cohort]), pipe.named_steps["clf"].coef_.ravel()


cols_global: dict[str, np.ndarray] = {}


def gene_table(cohort: str) -> pd.DataFrame:
    Xdf, ys = load(cohort)
    X, y = Xdf.to_numpy(dtype=float), ys.to_numpy()
    cols_global[cohort] = Xdf.columns.astype(str).to_numpy()
    f = pd.read_csv(FOLDS[cohort] / "folds.csv")
    f = f[f.method == "enlr"]
    jobs = [(int(r.seed), int(r.fold), json.loads(r.best_params)) for r in f.itertuples()]
    out = Parallel(n_jobs=-1, prefer="threads")(
        delayed(one_fold)(X, y, cohort, s, k, p) for s, k, p in jobs)
    n = len(out)
    coef = pd.DataFrame(0.0, index=range(n), columns=cols_global[cohort])
    for i, (names, c) in enumerate(out):
        coef.loc[i, names] = c
    nz = coef != 0
    t = pd.DataFrame({"probe": coef.columns, "selected_folds": nz.sum().to_numpy(),
                      "mean_coef": coef.mean().to_numpy(),
                      "sd_coef": coef.std(ddof=1).to_numpy() if n > 1 else 0.0})
    t = t[t.selected_folds > 0]
    sym = read_annot(PLATFORM[cohort])
    t["gene"] = t.probe.map(sym)
    t["n_folds"] = n
    t["k_chosen"] = ";".join(str(p.get("select__k")) for _, _, p in jobs)
    t = t.assign(abs_coef=t.mean_coef.abs()).sort_values("abs_coef", ascending=False)
    t["rank"] = np.arange(1, len(t) + 1)
    return t.drop(columns="abs_coef")


def main() -> None:
    out = RESULTS / "interpretability"
    out.mkdir(parents=True, exist_ok=True)
    tables = {}
    for cohort in ("golub", "andersson", "mile"):
        t = gene_table(cohort)
        t.to_csv(out / f"{cohort}_enlr_genes.csv", index=False)
        tables[cohort] = t
        top = t.dropna(subset=["gene"]).head(15)
        print(f"[interp] {cohort}: {len(t)} genes ever used; top 15 by |mean coef|:")
        print(top[["gene", "selected_folds", "n_folds", "mean_coef"]].round(3).to_string(index=False))
        for g in GOLUB_1999:
            r = t[t.gene == g]
            print(f"   {g}: rank {int(r['rank'].min()) if len(r) else '-'}")
    # overlap of the top 50 genes (best probe per gene)
    tops = {c: list(dict.fromkeys(t.dropna(subset=["gene"]).gene))[:50] for c, t in tables.items()}
    rows = []
    for g in sorted(set().union(*tops.values())):
        rows.append({"gene": g, **{c: (tops[c].index(g) + 1 if g in tops[c] else np.nan) for c in tops},
                     "golub1999_aml_high": g in GOLUB_1999})
    ov = pd.DataFrame(rows)
    ov["n_cohorts"] = ov[list(tops)].notna().sum(axis=1)
    ov = ov.sort_values(["n_cohorts", "golub"], ascending=[False, True])
    ov.to_csv(out / "overlap.csv", index=False)
    print("[interp] genes in the top 50 of at least two cohorts:")
    print(ov[ov.n_cohorts >= 2].to_string(index=False))


if __name__ == "__main__":
    main()
