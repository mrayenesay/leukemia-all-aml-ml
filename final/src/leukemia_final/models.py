"""Model pipelines and hyperparameter search spaces for the final study.

Two sets of search spaces are kept. ``INTERIM_SPACES`` are the ones registered
in the interim report (Appendix B); the leakage demonstration and the search
comparison were run on them. ``METHODS`` carries the spaces frozen for the
final study (final/PROTOCOL.md): after the ablations on the 38 development
samples the k, SVM C and l1-ratio ranges were widened, because the best
values sat on the edge of the registered grids. Every data-dependent step is a
stage of the ``Pipeline``, so the search refits it on each inner training fold
and the outer test fold never influences it.

Ties in the inner CV score are common with this few samples. ``GridSearchCV``
then keeps the first best candidate; the grids are listed from strong to weak
regularisation (small C first, few genes first), so a tie resolves to the
simpler model.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable

import numpy as np
from sklearn.ensemble import RandomForestClassifier
from sklearn.feature_selection import SelectKBest, f_classif
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GridSearchCV, RandomizedSearchCV, StratifiedKFold
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.svm import SVC
from sklearn.tree import DecisionTreeClassifier

from leukemia.config import SEED
from leukemia.preprocessing import Clipper, FoldChangeFilter, Log2

from .preprocessing import TopVariance

# registered in the interim report (Appendix B)
K_GRID_INTERIM = [10, 20, 50, 100, 200, 500]
C_SVM_INTERIM = list(np.logspace(-3, 3, 7))
L1_RATIO_INTERIM = [0.1, 0.5, 0.9, 1.0]

# frozen for the final study (final/PROTOCOL.md); "all" keeps every gene left
# after the fold-change filter
K_GRID = K_GRID_INTERIM + [1000, 2000, "all"]
C_SVM = list(np.logspace(-5, 3, 9))
L1_RATIO = [0.0] + L1_RATIO_INTERIM
C_LR = [1e-3, 1e-2, 1e-1, 1.0, 10.0, 100.0]
GAMMA_SVM = list(np.logspace(-5, -1, 5))


N_VARIABLE = 5000  # label-free prefilter for MILE (54,675 probe sets) and Andersson (21,370)


def cohort_steps(cohort: str) -> list:
    """Steps that depend on the measurement scale of the cohort, up to and
    including imputation. All are fitted on the training fold only.

    golub      Hu6800 MAS signal, linear scale: clip, fold-change filter, log2
               (leaves about 3,300 genes)
    mile       HG-U133 Plus 2.0, already log scale (range-scaled to [0, 1])
    andersson  two-colour cDNA log2 ratios, 7 % of the values missing
    transfer   genes common to all cohorts, already put into one representation
               (``transfer.represent``): only the source-fold median imputation
    For MILE and Andersson the N_VARIABLE most variable features of the training
    fold are kept (label-free; it bounds the cost of the searches and keeps
    "all genes" on a similar scale to Golub), then the gaps are imputed.
    """
    impute = ("impute", SimpleImputer(strategy="median"))
    if cohort == "golub":
        return [("clip", Clipper()), ("fold", FoldChangeFilter()), ("log2", Log2()), impute]
    if cohort == "transfer":
        return [impute]
    if cohort in ("mile", "andersson"):
        return [("var", TopVariance(N_VARIABLE)), impute]
    raise ValueError(f"no preprocessing defined for cohort {cohort!r}")


def build_pipeline(clf, cohort: str = "golub", memory=None, reducer=None) -> Pipeline:
    """``reducer`` (a transformer) replaces SelectKBest as the feature reduction;
    it becomes the step ``"code"`` (used by the autoencoder, bonus B1b)."""
    reduce = ("select", SelectKBest(f_classif, k=K_GRID[0])) if reducer is None         else ("code", reducer)
    return Pipeline(cohort_steps(cohort) + [
        ("scale", StandardScaler()),
        reduce,
        ("clf", clf),
    ], memory=memory)


@dataclass(frozen=True)
class Method:
    key: str
    label: str
    make: Callable[[], object]
    space: dict | list
    search: str = "grid"        # "grid" or "random"
    n_iter: int | None = None   # for random search
    reducer: Callable[[], object] | None = None  # replaces SelectKBest (see build_pipeline)


def spaces(k_grid: list, c_svm: list, l1_ratio: list) -> dict:
    """Search space of every method for the given k, SVM C and l1-ratio grids."""
    return {
        "dt": {"clf__max_depth": [1, 2, 3, None], "clf__min_samples_leaf": [4, 2, 1],
               "select__k": k_grid},
        "enlr": {"clf__C": C_LR, "clf__l1_ratio": l1_ratio, "select__k": k_grid},
        "svm": [{"clf__kernel": ["linear"], "clf__C": c_svm, "select__k": k_grid},
                {"clf__kernel": ["rbf"], "clf__C": c_svm, "clf__gamma": GAMMA_SVM,
                 "select__k": k_grid}],
        "rf": {"clf__n_estimators": [300, 1000], "clf__max_features": ["sqrt", 0.1, 0.3],
               "clf__min_samples_leaf": [4, 2, 1], "select__k": k_grid},
    }


INTERIM_SPACES = spaces(K_GRID_INTERIM, C_SVM_INTERIM, L1_RATIO_INTERIM)
_FROZEN = spaces(K_GRID, C_SVM, L1_RATIO)

METHODS: dict[str, Method] = {m.key: m for m in [
    Method("dt", "Decision tree (baseline)",
           lambda: DecisionTreeClassifier(class_weight="balanced", random_state=SEED),
           _FROZEN["dt"]),
    Method("enlr", "Elastic-net logistic regression",
           lambda: LogisticRegression(penalty="elasticnet", solver="saga", class_weight="balanced",
                                      max_iter=20000, random_state=SEED),
           _FROZEN["enlr"]),
    Method("svm", "Support vector machine", lambda: SVC(class_weight="balanced"), _FROZEN["svm"]),
    Method("rf", "Random forest",
           lambda: RandomForestClassifier(class_weight="balanced", random_state=SEED, n_jobs=1),
           _FROZEN["rf"], search="random", n_iter=20),
]}


def make_search(method: Method, seed: int, n_inner: int = 5, n_jobs: int = -1,
                cohort: str = "golub", space: dict | list | None = None, memory=None):
    """Inner-loop hyperparameter search for one outer training fold
    (``space`` overrides the method's frozen space; ``memory`` caches the
    pipeline's transformers, which changes speed only)."""
    space = method.space if space is None else space
    inner = StratifiedKFold(n_inner, shuffle=True, random_state=seed)
    common = dict(scoring="balanced_accuracy", cv=inner, n_jobs=n_jobs, refit=True,
                  error_score="raise")
    pipe = build_pipeline(method.make(), cohort, memory=memory,
                          reducer=None if method.reducer is None else method.reducer())
    if method.search == "random":
        return RandomizedSearchCV(pipe, space, n_iter=method.n_iter, random_state=seed,
                                  **common)
    return GridSearchCV(pipe, space, **common)
