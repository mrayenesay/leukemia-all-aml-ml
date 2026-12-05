"""Bonus models B1 (MLP, autoencoder) and B2 (TabPFN), registered in
PROTOCOL.md, "Bonus models B1 and B2", before any of them was fitted.

They are kept apart from ``models.METHODS`` so that the default runs of the
main study do not change; ``ALL_METHODS`` holds both.
"""
from __future__ import annotations

import numpy as np
from sklearn.base import BaseEstimator, TransformerMixin
from sklearn.linear_model import LogisticRegression
from sklearn.neural_network import MLPClassifier
from sklearn.utils.class_weight import compute_sample_weight

from leukemia.config import SEED

from .models import K_GRID, METHODS, Method


class BalancedMLP(MLPClassifier):
    """MLPClassifier trained with balanced sample weights (the counterpart of
    ``class_weight="balanced"`` in the other methods)."""

    def fit(self, X, y):
        return super().fit(X, y, sample_weight=compute_sample_weight("balanced", y))


class AutoencoderCode(TransformerMixin, BaseEstimator):
    """Label-free feature reduction: the code layer of an autoencoder
    input -> hidden -> n_code -> hidden -> input fitted on the training data.

    ReLU, mean squared error, Adam with weight decay, full-batch epochs, a fixed
    seed and one thread, so a fit is reproducible on the CPU.
    """

    def __init__(self, n_code: int = 8, hidden: int = 256, epochs: int = 300, lr: float = 1e-3,
                 weight_decay: float = 1e-4, random_state: int = SEED):
        self.n_code = n_code
        self.hidden = hidden
        self.epochs = epochs
        self.lr = lr
        self.weight_decay = weight_decay
        self.random_state = random_state

    def fit(self, X, y=None):
        import torch
        from torch import nn
        torch.set_num_threads(1)
        torch.manual_seed(self.random_state)
        X = torch.as_tensor(np.asarray(X, dtype=np.float32))
        p = X.shape[1]
        self.encoder_ = nn.Sequential(nn.Linear(p, self.hidden), nn.ReLU(),
                                      nn.Linear(self.hidden, self.n_code))
        decoder = nn.Sequential(nn.Linear(self.n_code, self.hidden), nn.ReLU(),
                                nn.Linear(self.hidden, p))
        params = list(self.encoder_.parameters()) + list(decoder.parameters())
        opt = torch.optim.Adam(params, lr=self.lr, weight_decay=self.weight_decay)
        loss_fn = nn.MSELoss()
        self.loss_curve_ = []
        for _ in range(self.epochs):
            opt.zero_grad()
            loss = loss_fn(decoder(self.encoder_(X)), X)
            loss.backward()
            opt.step()
            self.loss_curve_.append(float(loss))
        self.encoder_.eval()
        self.n_features_in_ = p
        return self

    def transform(self, X):
        import torch
        torch.set_num_threads(1)
        with torch.no_grad():
            Z = self.encoder_(torch.as_tensor(np.asarray(X, dtype=np.float32)))
        return Z.numpy().astype(float)


BONUS: dict[str, Method] = {m.key: m for m in [
    Method("mlp", "Multilayer perceptron (B1a)",
           lambda: BalancedMLP(activation="relu", solver="adam", learning_rate_init=1e-3,
                               max_iter=2000, early_stopping=False, random_state=SEED),
           {"clf__hidden_layer_sizes": [(64,), (256,), (256, 64)],
            "clf__alpha": [1e-4, 1e-2, 1.0, 10.0], "select__k": K_GRID},
           search="random", n_iter=20),
    Method("ae", "Autoencoder + logistic regression (B1b)",
           lambda: LogisticRegression(class_weight="balanced", max_iter=5000, random_state=SEED),
           {"code__n_code": [8, 32], "clf__C": [0.01, 1.0, 100.0]},
           reducer=lambda: AutoencoderCode()),
]}

ALL_METHODS: dict[str, Method] = {**METHODS, **BONUS}
