"""Random and Bayesian (Optuna TPE) versions of the registered searches.

Guide 6.4 asks for grid, randomized and Bayesian search to be tried and the
choice justified. The ranges are the registered ones (``models.py``); random
and TPE search sample them continuously instead of on a grid, with the same
budget of candidates for both. The comparison was run before the protocol was
frozen, so all three use the interim (registered) ranges.
"""
from __future__ import annotations

import numpy as np
import optuna
from scipy import stats
from sklearn.base import BaseEstimator, clone
from sklearn.model_selection import RandomizedSearchCV, StratifiedKFold, cross_val_score

from .models import INTERIM_SPACES, K_GRID_INTERIM, Method, build_pipeline

optuna.logging.set_verbosity(optuna.logging.WARNING)

K_RANGE = (min(K_GRID_INTERIM), max(K_GRID_INTERIM))
BUDGET = 30  # candidates per inner search for random and TPE


class LogUniformInt:
    """Integer drawn log-uniformly from [low, high] (for the number of genes)."""

    def __init__(self, low: int, high: int):
        self.low, self.high = low, high

    def rvs(self, random_state=None, size=None):
        rng = np.random.default_rng(random_state) if not hasattr(random_state, "uniform") \
            else random_state
        v = np.exp(rng.uniform(np.log(self.low), np.log(self.high + 1), size=size))
        return np.minimum(np.floor(v).astype(int), self.high)


def random_space(key: str) -> dict:
    k = {"select__k": LogUniformInt(*K_RANGE)}
    if key == "dt":
        return {"clf__max_depth": [1, 2, 3, None], "clf__min_samples_leaf": [1, 2, 4], **k}
    if key == "enlr":
        return {"clf__C": stats.loguniform(1e-3, 1e2), "clf__l1_ratio": stats.uniform(0.1, 0.9), **k}
    if key == "svm":
        return {"clf__kernel": ["linear", "rbf"], "clf__C": stats.loguniform(1e-3, 1e3),
                "clf__gamma": stats.loguniform(1e-5, 1e-1), **k}
    if key == "rf":
        return {"clf__n_estimators": [300, 1000], "clf__max_features": ["sqrt", 0.1, 0.3],
                "clf__min_samples_leaf": [1, 2, 4], **k}
    raise KeyError(key)


def suggest(trial: optuna.Trial, key: str) -> dict:
    p = {"select__k": trial.suggest_int("select__k", *K_RANGE, log=True)}
    if key == "dt":
        p["clf__max_depth"] = trial.suggest_categorical("clf__max_depth", [1, 2, 3, None])
        p["clf__min_samples_leaf"] = trial.suggest_categorical("clf__min_samples_leaf", [1, 2, 4])
    elif key == "enlr":
        p["clf__C"] = trial.suggest_float("clf__C", 1e-3, 1e2, log=True)
        p["clf__l1_ratio"] = trial.suggest_float("clf__l1_ratio", 0.1, 1.0)
    elif key == "svm":
        p["clf__kernel"] = trial.suggest_categorical("clf__kernel", ["linear", "rbf"])
        p["clf__C"] = trial.suggest_float("clf__C", 1e-3, 1e3, log=True)
        if p["clf__kernel"] == "rbf":
            p["clf__gamma"] = trial.suggest_float("clf__gamma", 1e-5, 1e-1, log=True)
    elif key == "rf":
        p["clf__n_estimators"] = trial.suggest_categorical("clf__n_estimators", [300, 1000])
        p["clf__max_features"] = trial.suggest_categorical("clf__max_features", ["sqrt", 0.1, 0.3])
        p["clf__min_samples_leaf"] = trial.suggest_categorical("clf__min_samples_leaf", [1, 2, 4])
    else:
        raise KeyError(key)
    return p


class OptunaSearch(BaseEstimator):
    """Minimal TPE search with the attributes nested_cv reads
    (``best_estimator_``, ``best_params_``, ``best_score_``)."""

    def __init__(self, method: Method, seed: int, n_trials: int = BUDGET, n_inner: int = 5,
                 n_jobs: int = 5, cohort: str = "golub"):
        self.method, self.seed, self.n_trials = method, seed, n_trials
        self.n_inner, self.n_jobs, self.cohort = n_inner, n_jobs, cohort

    def fit(self, X, y):
        base = build_pipeline(self.method.make(), self.cohort)
        cv = StratifiedKFold(self.n_inner, shuffle=True, random_state=self.seed)

        def objective(trial):
            pipe = clone(base).set_params(**suggest(trial, self.method.key))
            return cross_val_score(pipe, X, y, cv=cv, scoring="balanced_accuracy",
                                   n_jobs=self.n_jobs).mean()

        study = optuna.create_study(direction="maximize",
                                    sampler=optuna.samplers.TPESampler(seed=self.seed))
        study.optimize(objective, n_trials=self.n_trials)
        self.best_params_ = suggest(optuna.trial.FixedTrial(study.best_params), self.method.key)
        self.best_score_ = study.best_value
        self.best_estimator_ = clone(base).set_params(**self.best_params_).fit(X, y)
        return self


def make_search_by(kind: str, method: Method, seed: int, n_jobs: int = -1, cohort: str = "golub"):
    """``kind`` is "grid" (registered), "random" or "tpe" (same budget)."""
    from .models import make_search
    if kind == "grid":
        space = INTERIM_SPACES[method.key]
        if method.search == "random":  # RF: run the full registered grid for this comparison
            from sklearn.model_selection import GridSearchCV
            return GridSearchCV(build_pipeline(method.make(), cohort), space,
                                scoring="balanced_accuracy", n_jobs=n_jobs,
                                cv=StratifiedKFold(5, shuffle=True, random_state=seed))
        return make_search(method, seed, n_jobs=n_jobs, cohort=cohort, space=space)
    if kind == "random":
        return RandomizedSearchCV(build_pipeline(method.make(), cohort), random_space(method.key),
                                  n_iter=BUDGET, scoring="balanced_accuracy", random_state=seed,
                                  cv=StratifiedKFold(5, shuffle=True, random_state=seed),
                                  n_jobs=n_jobs)
    if kind == "tpe":
        return OptunaSearch(method, seed, cohort=cohort)
    raise KeyError(kind)
