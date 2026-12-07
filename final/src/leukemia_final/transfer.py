"""Transfer of models between cohorts (PROTOCOL.md, "Transfer between cohorts").

A model is tuned on one whole cohort and applied once to another, on the genes
common to all cohorts, under one of three representations:

fixed    values as they are; the pipeline's imputation and z-scoring use the
         source statistics only
zscore   each cohort standardised gene-wise with its own mean and SD
         (label-free but transductive: needs the whole target set)
rank     within-sample percentile rank over the common genes
"""
from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import optimize
from sklearn.metrics import balanced_accuracy_score, roc_auc_score

from leukemia.data import collapse_to_genes, load_andersson, load_mile, read_annot
from leukemia.preprocessing import Clipper

from . import lock

COHORTS = ("golub", "mile", "andersson")
NAMES = {"golub": "Golub", "mile": "MILE", "andersson": "Andersson"}
REPRESENTATIONS = ("fixed", "zscore", "rank")
PROBABILISTIC = ("enlr", "rf")  # methods whose probabilities are calibrated
N_BOOT = 2000
PREVALENCES = (0.1, 0.2, 0.3, 0.4, 0.5, 0.6)
N_SUBSETS = 200
MAX_SUBSET = 300


GOLUB_DETAIL = "transfer study: Golub as source and target"


def gene_level(cohort: str, script: str = "run_transfer.py", detail: str = GOLUB_DETAIL):
    """(X genes, y, lineage) for one cohort; lineage is "T", "B", "AML" or None."""
    if cohort == "golub":
        ds, X, y = lock.golub("all72", open_locked=True, script=script, detail=detail)
        X = pd.DataFrame(np.log2(Clipper().fit_transform(X)), index=X.index, columns=X.columns)
        return collapse_to_genes(X, read_annot("GPL80")), y, None
    if cohort == "mile":
        ds = load_mile()
        X = ds.X.astype(float)
        X = X.loc[:, X.notna().any()]  # 45 probe sets are empty in every array
        sub = ds.meta["subtype"].astype(str)
        lin = np.where(ds.y == 1, "AML", np.where(sub.str.contains("T-ALL"), "T", "B"))
        return collapse_to_genes(X, read_annot("GPL570")), ds.y, pd.Series(lin, index=X.index)
    if cohort == "andersson":
        ds = load_andersson()
        lin = ds.meta["lineage"].map({"AML": "AML", "T-cell ALL": "T", "B-lineage ALL": "B"})
        return collapse_to_genes(ds.X.astype(float), read_annot("GPL4861")), ds.y, lin
    raise ValueError(cohort)


def load_common(cohorts=COHORTS, detail: str = GOLUB_DETAIL):
    """Gene-level data of every cohort restricted to the genes common to all
    (``detail`` goes into the Golub lock log)."""
    data = {c: gene_level(c, detail=detail) for c in cohorts}
    common = sorted(set.intersection(*(set(d[0].columns) for d in data.values())))
    return {c: (X[common], y, lin) for c, (X, y, lin) in data.items()}, common


def represent(X: pd.DataFrame, how: str) -> pd.DataFrame:
    """Put one cohort (or a subset of one) into a representation. Labels are
    never used; ``zscore`` uses only the statistics of ``X`` itself."""
    if how == "fixed":
        return X
    if how == "zscore":
        sd = X.std(ddof=0).replace(0, 1.0).fillna(1.0)
        return (X - X.mean()) / sd
    if how == "rank":
        return X.rank(axis=1, pct=True)
    raise ValueError(how)


# --------------------------------------------------------------------------- calibration

def _logit(p):
    p = np.clip(np.asarray(p, dtype=float), 1e-6, 1 - 1e-6)
    return np.log(p / (1 - p))


def _nll(theta, lp, y):
    a, b = theta
    z = a + b * lp
    return float(np.sum(np.logaddexp(0, z) - y * z))


def calibration(y, prob) -> dict:
    """Calibration intercept (calibration-in-the-large, slope fixed at 1),
    calibration slope, observed/expected ratio and Brier score."""
    y, prob = np.asarray(y, dtype=float), np.asarray(prob, dtype=float)
    lp = _logit(prob)
    # intercept with the linear predictor as an offset: solve sum(y - sigmoid(a + lp)) = 0
    f = lambda a: float(np.sum(y - 1 / (1 + np.exp(-(a + lp)))))  # noqa: E731
    intercept = optimize.brentq(f, -30, 30) if f(-30) * f(30) < 0 else np.nan
    res = optimize.minimize(_nll, x0=[0.0, 1.0], args=(lp, y), method="L-BFGS-B")
    return {"cal_intercept": intercept, "cal_slope": float(res.x[1]),
            "oe_ratio": float(y.mean() / prob.mean()) if prob.mean() > 0 else np.nan,
            "brier": float(np.mean((prob - y) ** 2))}


# --------------------------------------------------------------------------- bootstrap

def boot_indices(y, n_boot: int = N_BOOT, seed: int = 42) -> list[np.ndarray]:
    """Resamples of the target with both classes present, shared by every model
    and representation so that differences can be bootstrapped paired."""
    rng = np.random.default_rng(seed)
    y = np.asarray(y)
    out = []
    while len(out) < n_boot:
        i = rng.integers(0, len(y), len(y))
        if 0 < y[i].sum() < len(i):
            out.append(i)
    return out


def boot_ci(y, pred, score, idx) -> dict:
    y, pred, score = map(np.asarray, (y, pred, score))
    ba = [balanced_accuracy_score(y[i], pred[i]) for i in idx]
    auc = [roc_auc_score(y[i], score[i]) for i in idx]
    return {"ba_lo": np.percentile(ba, 2.5), "ba_hi": np.percentile(ba, 97.5),
            "auc_lo": np.percentile(auc, 2.5), "auc_hi": np.percentile(auc, 97.5)}


def paired_boot_diff(y, pred_a, pred_b, idx) -> dict:
    """Balanced accuracy of a minus b, with a percentile CI and a two-sided
    bootstrap p-value."""
    y, pred_a, pred_b = map(np.asarray, (y, pred_a, pred_b))
    d = np.array([balanced_accuracy_score(y[i], pred_a[i]) - balanced_accuracy_score(y[i], pred_b[i])
                  for i in idx])
    obs = balanced_accuracy_score(y, pred_a) - balanced_accuracy_score(y, pred_b)
    p = 2 * min((d <= 0).mean(), (d >= 0).mean())
    return {"diff": obs, "lo": np.percentile(d, 2.5), "hi": np.percentile(d, 97.5), "p": min(1.0, p)}


# --------------------------------------------------------------------------- prevalence

def subset_size(y, prevalences=PREVALENCES, cap: int = MAX_SUBSET) -> int:
    """Largest n for which every prevalence can be drawn without replacement."""
    n_pos, n_neg = int(np.sum(y)), int(len(y) - np.sum(y))
    return int(min(cap, n_pos / max(prevalences), n_neg / (1 - min(prevalences))))


def prevalence_subsets(y, n: int, prevalences=PREVALENCES, n_subsets: int = N_SUBSETS,
                       seed: int = 42):
    """Yield (prevalence, repeat, positional indices) of class-mix subsets."""
    rng = np.random.default_rng(seed)
    y = np.asarray(y)
    pos, neg = np.flatnonzero(y == 1), np.flatnonzero(y == 0)
    for pi in prevalences:
        n_pos = int(round(pi * n))
        for r in range(n_subsets):
            yield pi, r, np.concatenate([rng.choice(pos, n_pos, replace=False),
                                         rng.choice(neg, n - n_pos, replace=False)])
