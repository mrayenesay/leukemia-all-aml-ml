"""Figures for the final paper, drawn from final/results/ (English labels).

Each figure is skipped if its results are not there yet.

    python final/scripts/make_final_figures.py               # dev38 results
    python final/scripts/make_final_figures.py --mode all72  # after the lock is opened

The transfer figures do not depend on --mode (Golub enters them with all 72).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import leukemia_final  # noqa: E402,F401
from leukemia.plotting import (AQUA, BLUE, COL_W, GRID, INK, INK2, ORANGE, PAGE_W,  # noqa: E402
                               VIOLET, panel_label, set_style)
from leukemia_final.models import K_GRID  # noqa: E402
from leukemia_final.paths import FIGURES, RESULTS  # noqa: E402
from matplotlib import pyplot as plt  # noqa: E402

# fixed method order and colours (same slots in every figure)
METHOD_COLORS = {"dt": INK2, "enlr": BLUE, "svm": ORANGE, "rf": AQUA}
METHOD_NAMES = {"dt": "DT", "enlr": "EN-LR", "svm": "SVM", "rf": "RF"}
# transfer: directions in reading order, one colour per representation
DIRECTIONS = [("golub", "mile"), ("golub", "andersson"), ("mile", "golub"),
              ("mile", "andersson"), ("andersson", "golub"), ("andersson", "mile")]
COHORT_NAMES = {"golub": "Golub", "mile": "MILE", "andersson": "Andersson"}
REP_NAMES = {"fixed": "fixed", "zscore": "cohort z-score", "rank": "rank"}
REP_COLORS = {"fixed": INK2, "zscore": BLUE, "rank": VIOLET}
PROTOCOL_NAMES = {"proper": "nested (proper)", "selection_outside": "selection outside CV",
                  "tuning_outside": "tuning on test folds", "both": "both shortcuts"}


def save(fig, name: str, mode: str | None) -> None:
    FIGURES.mkdir(parents=True, exist_ok=True)
    stem = name if mode is None else f"{name}_{mode}"
    for ext in ("pdf", "png"):
        fig.savefig(FIGURES / f"{stem}.{ext}")
    plt.close(fig)
    print(f"[fig] {stem}")


def fig_cv_scores(mode: str) -> None:
    p = RESULTS / "golub_cv" / mode / "folds.csv"
    if not p.exists():
        return
    f = pd.read_csv(p)
    methods = [m for m in METHOD_COLORS if m in set(f.method)]
    fig, axes = plt.subplots(1, 2, figsize=(COL_W, 1.7), sharey=True)
    rng = np.random.default_rng(0)
    for ax, metric, title, letter in ((axes[0], "balanced_accuracy", "Balanced accuracy", "a"),
                                      (axes[1], "roc_auc", "ROC-AUC", "b")):
        data = [f.loc[f.method == m, metric].to_numpy() for m in methods]
        bp = ax.boxplot(data, widths=0.5, showfliers=False, patch_artist=True,
                        medianprops={"color": INK, "lw": 1.2})
        for patch, m in zip(bp["boxes"], methods):
            patch.set(facecolor="white", edgecolor=METHOD_COLORS[m], lw=1)
        for i, (d, m) in enumerate(zip(data, methods), start=1):
            ax.scatter(i + rng.uniform(-0.15, 0.15, len(d)), d, s=6, color=METHOD_COLORS[m],
                       alpha=0.7, lw=0, zorder=3)
        ax.set_xticks(range(1, len(methods) + 1), [METHOD_NAMES[m] for m in methods])
        ax.set_title(title)
        panel_label(ax, letter)
    axes[0].set_ylabel("outer-fold score (25 folds)")
    fig.tight_layout(w_pad=0.5)
    save(fig, "fig_cv_scores", mode)


def fig_leakage(mode: str) -> None:
    d = RESULTS / "leakage" / mode
    if not (d / "summary.json").exists():
        return
    perm = pd.read_csv(d / "permuted_labels.csv")
    summ = json.loads((d / "summary.json").read_text())
    protocols = list(PROTOCOL_NAMES)
    fig, ax = plt.subplots(figsize=(COL_W, 1.9))
    bins = np.linspace(0, 1, 26)
    colors = [BLUE, ORANGE, VIOLET, AQUA]
    for i, (p, c) in enumerate(zip(protocols, colors)):
        v = perm.loc[perm.protocol == p, "balanced_accuracy"].to_numpy()
        h, e = np.histogram(v, bins=bins)
        y0 = i * 1.1
        ax.bar(e[:-1], h / h.max(), width=np.diff(e) * 0.92, bottom=y0, align="edge", color=c,
               alpha=0.85, lw=0)
        real = summ[p]["real_ba"]["mean"]
        ax.plot([real, real], [y0, y0 + 1], color=INK, lw=1.2)
        ax.text(0.02, y0 + 0.5, f"{PROTOCOL_NAMES[p]}\nperm. mean {v.mean():.2f}", fontsize=6.3,
                va="center", color=INK)
    ax.axvline(0.5, color=INK2, lw=0.6, ls=":")
    ax.set_yticks([])
    ax.spines["left"].set_visible(False)
    ax.set_xlim(0, 1.02)
    ax.set_xlabel("balanced accuracy (bars: permuted labels; black line: real labels)")
    ax.grid(axis="y", visible=False)
    fig.tight_layout()
    save(fig, "fig_leakage", mode)


def fig_kcurve(mode: str) -> None:
    p = RESULTS / "ablation" / mode / "kcurve.csv"
    if not p.exists():
        return
    k = pd.read_csv(p)
    fig, axes = plt.subplots(1, 2, figsize=(PAGE_W * 0.62, 1.8), sharex=True)
    for ax, col, title, letter in ((axes[0], "ba", "Balanced accuracy", "a"),
                                   (axes[1], "auc", "ROC-AUC", "b")):
        for m in [m for m in METHOD_COLORS if m in set(k.method)]:
            g = k[k.method == m]
            x = np.arange(len(g))
            ax.errorbar(x, g[f"{col}_mean"], yerr=g[f"{col}_sd"], color=METHOD_COLORS[m], lw=1.2,
                        marker="o", ms=3, capsize=1.5, elinewidth=0.6, label=METHOD_NAMES[m])
        ax.set_xticks(x, g["k"].astype(str), rotation=45)
        ax.set_xlabel("genes kept (k)")
        ax.set_title(title)
        panel_label(ax, letter)
    axes[0].set_ylabel("mean ± SD over 25 folds")
    handles, labels = axes[0].get_legend_handles_labels()
    fig.legend(handles, labels, loc="upper center", ncol=4, frameon=False,
               bbox_to_anchor=(0.5, 1.0))
    fig.tight_layout(w_pad=0.6, rect=(0, 0, 1, 0.9))
    save(fig, "fig_kcurve", mode)


def fig_sensitivity(mode: str) -> None:
    d = RESULTS / "ablation" / mode
    if not (d / "sensitivity_svm.csv").exists():
        return
    fig, axes = plt.subplots(1, 2, figsize=(PAGE_W * 0.62, 1.8))
    s = pd.read_csv(d / "sensitivity_svm.csv")
    s = s[s.clf__kernel == "linear"].assign(k=lambda d: d.select__k.astype(str))
    shown = {"10", "50", "200", "500", "2000", "all"}  # a readable subset of the k grid
    ks = [str(k) for k in K_GRID if str(k) in shown and str(k) in set(s.k)]
    shades = plt.cm.Oranges(np.linspace(0.35, 1, len(ks)))
    for k, c in zip(ks, shades):
        g = s[s.k == k].sort_values("clf__C")
        axes[0].plot(g.clf__C, g.mean_test_score, color=c, marker="o", ms=2.5, label=f"k={k}")
    axes[0].set_xscale("log")
    axes[0].set_xlabel("C")
    axes[0].set_ylabel("inner-CV balanced accuracy")
    axes[0].set_title("Linear SVM")
    axes[0].legend(ncol=2, fontsize=5.8, loc="lower right")
    panel_label(axes[0], "a")
    if (d / "sensitivity_enlr.csv").exists():
        e = pd.read_csv(d / "sensitivity_enlr.csv")
        best = e.groupby(["clf__l1_ratio", "clf__C"]).mean_test_score.max().unstack()
        im = axes[1].imshow(best.to_numpy(), cmap="Blues", vmin=0.5, vmax=1, aspect="auto",
                            origin="lower")
        axes[1].set_xticks(range(best.shape[1]), [f"{c:g}" for c in best.columns])
        axes[1].set_yticks(range(best.shape[0]), [f"{r:g}" for r in best.index])
        axes[1].set_xlabel("C")
        axes[1].set_ylabel(r"$\ell_1$ ratio")
        axes[1].set_title("EN-LR (best over k)")
        axes[1].grid(False)
        fig.colorbar(im, ax=axes[1], fraction=0.05, pad=0.03).ax.tick_params(labelsize=6)
        panel_label(axes[1], "b")
    fig.tight_layout(w_pad=0.8)
    save(fig, "fig_sensitivity", mode)


def fig_search(mode: str) -> None:
    p = RESULTS / "search_comparison" / mode / "summary.csv"
    if not p.exists():
        return
    s = pd.read_csv(p)
    kinds = ["grid", "random", "tpe"]
    names = {"grid": "grid", "random": "random (30)", "tpe": "TPE (30)"}
    fig, axes = plt.subplots(1, 2, figsize=(PAGE_W * 0.62, 1.7))
    methods = [m for m in METHOD_COLORS if m in set(s.method)]
    for j, m in enumerate(methods):
        g = s[s.method == m].set_index("search").reindex(kinds)
        x = np.arange(len(kinds)) + (j - (len(methods) - 1) / 2) * 0.16
        axes[0].errorbar(x, g.ba_mean, yerr=g.ba_sd, ls="", marker="o", ms=3.5, capsize=1.5,
                         elinewidth=0.6, color=METHOD_COLORS[m], label=METHOD_NAMES[m])
        axes[1].plot(x, g.seconds / 60, ls="", marker="o", ms=3.5, color=METHOD_COLORS[m])
    for ax in axes:
        ax.set_xticks(range(len(kinds)), [names[k] for k in kinds])
    axes[0].set_ylabel("outer balanced accuracy")
    axes[1].set_ylabel("wall time (min, 25 folds)")
    axes[0].legend(ncol=2, loc="lower left", fontsize=6)
    panel_label(axes[0], "a")
    panel_label(axes[1], "b")
    fig.tight_layout(w_pad=0.8)
    save(fig, "fig_search", mode)


def _direction_label(src: str, tgt: str) -> str:
    return f"{COHORT_NAMES[src]} → {COHORT_NAMES[tgt]}"


def _cell_text(v: float) -> str:
    return f"{v:.2f}".lstrip("0") if v < 0.995 else "1"


def fig_transfer(_mode: str) -> None:
    """Balanced accuracy and ROC-AUC of every direction, representation and method."""
    p = RESULTS / "transfer" / "metrics.csv"
    if not p.exists():
        return
    m = pd.read_csv(p).set_index(["train", "test", "representation", "method"])
    reps, methods = list(REP_NAMES), list(METHOD_NAMES)
    cols = [(r, k) for r in reps for k in methods]
    fig, axes = plt.subplots(1, 2, figsize=(PAGE_W, 2.05), sharey=True)
    cmap = plt.cm.Blues
    for ax, metric, title, letter in ((axes[0], "balanced_accuracy", "Balanced accuracy", "a"),
                                      (axes[1], "roc_auc", "ROC-AUC", "b")):
        Z = np.array([[m.loc[(s, t, r, k), metric] for r, k in cols] for s, t in DIRECTIONS])
        im = ax.imshow(Z, cmap=cmap, vmin=0.5, vmax=1.0, aspect="auto")
        for i in range(Z.shape[0]):
            for j in range(Z.shape[1]):
                dark = Z[i, j] > 0.82
                ax.text(j, i, _cell_text(Z[i, j]), ha="center", va="center", fontsize=5.6,
                        color="white" if dark else INK)
        for b in range(1, len(reps)):  # gaps between the representation groups
            ax.axvline(b * len(methods) - 0.5, color="white", lw=2.5)
        ax.set_xticks(range(len(cols)), [METHOD_NAMES[k] for _, k in cols], rotation=90,
                      fontsize=6)
        for g, r in enumerate(reps):
            ax.text((g + 0.5) * len(methods) - 0.5, -0.75, REP_NAMES[r], ha="center",
                    va="bottom", fontsize=7, color=INK)
        ax.set_yticks(range(len(DIRECTIONS)), [_direction_label(s, t) for s, t in DIRECTIONS])
        ax.tick_params(length=0)
        ax.grid(False)
        for sp in ax.spines.values():
            sp.set_visible(False)
        ax.set_title(title, pad=17)
        panel_label(ax, letter)
    cb = fig.colorbar(im, ax=axes, fraction=0.02, pad=0.01)
    cb.ax.tick_params(labelsize=6)
    cb.outline.set_visible(False)
    save(fig, "fig_transfer", None)


def fig_prevalence(_mode: str) -> None:
    for method in ("enlr", "rf"):  # EN-LR for the paper, RF as the non-linear check
        _prevalence(method)


def _prevalence(method: str) -> None:
    """K4: the trained source model applied to target subsets with AML share pi."""
    p = RESULTS / "transfer" / "prevalence.csv"
    if not p.exists():
        return
    v = pd.read_csv(p)
    v = v[v.method == method]
    mt = pd.read_csv(RESULTS / "transfer" / "metrics.csv")
    own = {t: (g.tp + g.fn).iloc[0] / g.n_test.iloc[0] for t, g in mt.groupby("test")}
    fig, axes = plt.subplots(2, len(DIRECTIONS), figsize=(PAGE_W, 2.9), sharex=True,
                             sharey="row")
    styles = {"fixed": dict(ls="--"), "zscore": dict(ls="-"), "rank": dict(ls=":")}
    for j, (s, t) in enumerate(DIRECTIONS):
        d = v[(v.train == s) & (v.test == t)]
        for row, col, ylab in ((0, "balanced_accuracy", "balanced accuracy"),
                               (1, "frac_pred_aml", "share called AML")):
            ax = axes[row, j]
            for r in REP_NAMES:
                g = d[d.representation == r].sort_values("prevalence")
                ax.fill_between(g.prevalence, g[f"{col}_lo"], g[f"{col}_hi"],
                                color=REP_COLORS[r], alpha=0.15, lw=0)
                ax.plot(g.prevalence, g[f"{col}_mean"], color=REP_COLORS[r], marker="o", ms=2.5,
                        lw=1.2, label=REP_NAMES[r], **styles[r])
            ax.axvline(own[s], color=INK2, lw=0.6, ls=(0, (1, 2)))
            if row == 1:
                ax.plot([0.1, 0.6], [0.1, 0.6], color=INK, lw=0.6, ls="-", alpha=0.5)
            if j == 0:
                ax.set_ylabel(ylab)
            if row == 0:
                ax.set_title(_direction_label(s, t), fontsize=7.5)
        axes[0, j].set_ylim(0.45, 1.02)
        axes[1, j].set_ylim(-0.02, 1.02)
        axes[1, j].set_xticks([0.1, 0.3, 0.5])
    panel_label(axes[0, 0], "a")
    panel_label(axes[1, 0], "b")
    handles, labels = axes[0, 0].get_legend_handles_labels()
    handles.append(plt.Line2D([], [], color=INK2, lw=0.6, ls=(0, (1, 2))))
    labels.append("source AML share")
    handles.append(plt.Line2D([], [], color=INK, lw=0.6, alpha=0.5))
    labels.append("share called AML = $\pi$")
    fig.legend(handles, labels, loc="upper center", ncol=5, frameon=False,
               bbox_to_anchor=(0.5, 1.03))
    fig.tight_layout(w_pad=0.4, h_pad=0.6, rect=(0, 0.035, 1, 0.94))
    fig.text(0.5, 0.0, r"AML share $\pi$ of the target subset", ha="center", va="bottom",
             fontsize=8, color=INK)
    save(fig, f"fig_prevalence_{method}", None)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--mode", default="dev38", choices=["dev38", "all72"])
    args = ap.parse_args()
    set_style()
    plt.rcParams["grid.color"] = GRID
    for fn in (fig_cv_scores, fig_leakage, fig_kcurve, fig_sensitivity, fig_search,
               fig_transfer, fig_prevalence):
        fn(args.mode)


if __name__ == "__main__":
    main()
