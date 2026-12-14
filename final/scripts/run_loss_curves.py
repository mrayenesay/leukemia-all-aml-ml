"""Training and validation loss per epoch for the bonus networks (guide 6.5, 8.1).

For the five outer folds of the first CV seed (42), the MLP and the
autoencoder are retrained epoch by epoch with the hyperparameters their inner
search chose (read from the bonus folds.csv). The training loss is computed on
the outer training part and the validation loss on the outer test part; the
curves are only drawn, never used to choose anything.

- MLP: balanced (sample-weighted) log loss, one ``partial_fit`` per epoch, for
  as many epochs as the ordinary fit ran (``n_iter_``).
- Autoencoder: mean squared reconstruction error, 300 full-batch epochs.

    python final/scripts/run_loss_curves.py

Writes results/loss_curves/<cohort>_<model>.csv. Golub uses all 72 samples,
so the read is logged.
"""
from __future__ import annotations

import json
import sys
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import leukemia_final  # noqa: E402,F401
from leukemia.data import load_andersson, load_mile  # noqa: E402
from sklearn.base import clone  # noqa: E402
from sklearn.metrics import log_loss  # noqa: E402
from sklearn.model_selection import StratifiedKFold  # noqa: E402
from sklearn.utils.class_weight import compute_sample_weight  # noqa: E402
from leukemia_final import lock  # noqa: E402
from leukemia_final.bonus import BONUS  # noqa: E402
from leukemia_final.models import make_search  # noqa: E402
from leukemia_final.paths import RESULTS  # noqa: E402

FOLDS = {"golub": RESULTS / "golub_cv" / "all72_bonus", "andersson": RESULTS / "cohort_cv" / "andersson_bonus",
         "mile": RESULTS / "cohort_cv" / "mile_bonus"}
SEED = 42


def load(cohort):
    if cohort == "golub":
        _, X, y = lock.golub("all72", open_locked=True, script="run_loss_curves.py",
                             detail="loss curves of the bonus networks, all72 outer folds of seed 42")
        return X, y
    ds = {"mile": load_mile, "andersson": load_andersson}[cohort]()
    return ds.X, ds.y


def front(method_key, cohort, params):
    """The fitted-per-fold steps before the network, and the network itself."""
    pipe = make_search(BONUS[method_key], SEED, cohort=cohort).estimator.set_params(**params)
    if method_key == "ae":
        return pipe[:-2], pipe.named_steps["code"]  # up to the scaler; the autoencoder
    return pipe[:-1], pipe.named_steps["clf"]


def mlp_curve(mlp, Xtr, ytr, Xte, yte):
    ref = clone(mlp).fit(Xtr, ytr)
    net = clone(mlp)
    wtr, wte = compute_sample_weight("balanced", ytr), compute_sample_weight("balanced", yte)
    rows = []
    for epoch in range(1, ref.n_iter_ + 1):
        super(type(net), net).partial_fit(Xtr, ytr, sample_weight=wtr, classes=[0, 1])
        rows.append({"epoch": epoch,
                     "train_loss": log_loss(ytr, net.predict_proba(Xtr), sample_weight=wtr),
                     "val_loss": log_loss(yte, net.predict_proba(Xte), sample_weight=wte)})
    return rows


def ae_curve(ae, Xtr, Xte):
    import torch
    from torch import nn
    torch.set_num_threads(1)
    torch.manual_seed(ae.random_state)
    A, B = (torch.as_tensor(np.asarray(Z, dtype=np.float32)) for Z in (Xtr, Xte))
    p = A.shape[1]
    enc = nn.Sequential(nn.Linear(p, ae.hidden), nn.ReLU(), nn.Linear(ae.hidden, ae.n_code))
    dec = nn.Sequential(nn.Linear(ae.n_code, ae.hidden), nn.ReLU(), nn.Linear(ae.hidden, p))
    opt = torch.optim.Adam(list(enc.parameters()) + list(dec.parameters()), lr=ae.lr,
                           weight_decay=ae.weight_decay)
    mse = nn.MSELoss()
    rows = []
    for epoch in range(1, ae.epochs + 1):  # same loop as AutoencoderCode.fit
        opt.zero_grad()
        loss = mse(dec(enc(A)), A)
        loss.backward()
        opt.step()
        with torch.no_grad():
            val = float(mse(dec(enc(B)), B))
        rows.append({"epoch": epoch, "train_loss": float(loss), "val_loss": val})
    return rows


def main() -> None:
    warnings.filterwarnings("ignore")
    out = RESULTS / "loss_curves"
    out.mkdir(parents=True, exist_ok=True)
    for cohort in ("golub", "andersson", "mile"):
        Xdf, ys = load(cohort)
        X, y = Xdf.to_numpy(dtype=float), ys.to_numpy()
        f = pd.read_csv(FOLDS[cohort] / "folds.csv")
        splits = list(StratifiedKFold(5, shuffle=True, random_state=SEED).split(X, y))
        for key in ("mlp", "ae"):
            rows = []
            for r in f[(f.method == key) & (f.seed == SEED)].itertuples():
                tr, te = splits[int(r.fold)]
                pre, net = front(key, cohort, json.loads(r.best_params))
                pre.fit(X[tr], y[tr])
                Xtr, Xte = pre.transform(X[tr]), pre.transform(X[te])
                curve = mlp_curve(net, Xtr, y[tr], Xte, y[te]) if key == "mlp" else ae_curve(net, Xtr, Xte)
                rows += [{"fold": int(r.fold), **c} for c in curve]
            d = pd.DataFrame(rows)
            d.to_csv(out / f"{cohort}_{key}.csv", index=False)
            last = d.groupby("fold").tail(1)
            print(f"[loss] {cohort} {key}: epochs {d.groupby('fold').epoch.max().tolist()}, "
                  f"final train {last.train_loss.mean():.3f}, val {last.val_loss.mean():.3f}", flush=True)


if __name__ == "__main__":
    main()
