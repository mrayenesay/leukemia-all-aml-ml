"""Preprocessing steps added for the final phase (MILE and Andersson)."""
from __future__ import annotations

import warnings

import numpy as np
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.utils.validation import check_is_fitted


class TopVariance(BaseEstimator, TransformerMixin):
    """Keep the ``k`` features with the largest variance in the training fold.

    Label-free, so it adds no selection bias. Missing values are ignored when
    the variance is computed; a feature that is empty in every training
    sample gets variance -inf and is never kept. (The interim ``VarianceTopK``
    ranks such NaN variances first, so it is not used on cohorts with empty
    features.) Running it before imputation means only ``k`` features have to
    be imputed.
    """

    def __init__(self, k: int = 5000):
        self.k = k

    def fit(self, X, y=None):
        X = np.asarray(X, dtype=float)
        with warnings.catch_warnings():  # "degrees of freedom <= 0" for empty columns
            warnings.simplefilter("ignore", RuntimeWarning)
            v = np.nanvar(X, axis=0)
        v = np.where(np.isnan(v), -np.inf, v)
        k = min(self.k, int(np.isfinite(v).sum()))
        self.support_ = np.zeros(X.shape[1], dtype=bool)
        self.support_[np.argsort(-v, kind="stable")[:k]] = True
        self.n_features_in_ = X.shape[1]
        return self

    def transform(self, X):
        check_is_fitted(self, "support_")
        return np.asarray(X)[:, self.support_]

