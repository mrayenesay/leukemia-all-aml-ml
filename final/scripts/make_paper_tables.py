"""LaTeX tables and number macros for the final paper, read from final/results/.

Every number in final/paper/main.tex that comes from an experiment is either
in one of these tables or a macro defined here, so the paper can be checked
against the result files (course guide 6.9).

    python final/scripts/make_paper_tables.py

Writes final/paper/generated/{numbers,tab_golub,tab_cohorts,tab_space}.tex.
A method whose result file is missing is shown as a dash.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from leukemia_final.paths import RESULTS  # noqa: E402

OUT = Path(__file__).resolve().parents[1] / "paper" / "generated"
NAMES = {"dt": "DT", "enlr": "EN-LR", "svm": "SVM", "rf": "RF", "mlp": "MLP (B1)",
         "ae": "AE + LR (B1)", "tabpfn": "TabPFN (B2)"}
MAIN = ["dt", "enlr", "svm", "rf"]


def f3(x) -> str:
    return "--" if x is None or (isinstance(x, float) and np.isnan(x)) else f"{x:.3f}"


def summary(group: str, name: str) -> pd.DataFrame:
    """Rows: method; columns: metric -> (mean, sd, lo, hi), main and bonus runs together."""
    parts = []
    for d in (RESULTS / group / name, RESULTS / group / f"{name}_bonus"):
        if (d / "summary.csv").exists():
            parts.append(pd.read_csv(d / "summary.csv"))
    s = pd.concat(parts)
    return s.set_index(["method", "metric"])


def folds(group: str, name: str) -> pd.DataFrame:
    parts = [pd.read_csv(d / "folds.csv") for d in (RESULTS / group / name, RESULTS / group / f"{name}_bonus")
             if (d / "folds.csv").exists()]
    return pd.concat(parts)


def get(s, m, metric, col="mean"):
    try:
        return float(s.loc[(m, metric), col])
    except KeyError:
        return np.nan


def bold_best(cells: dict, values: dict) -> dict:
    """Bold the best value of a column (ties all bold)."""
    v = {m: x for m, x in values.items() if not np.isnan(x)}
    if not v:
        return cells
    best = max(round(x, 3) for x in v.values())
    return {m: (f"\\textbf{{{c}}}" if m in v and round(v[m], 3) == best else c) for m, c in cells.items()}


def tab_golub(macros: dict) -> str:
    s = summary("golub_cv", "all72")
    fo = folds("golub_cv", "all72")
    sp = pd.concat([pd.read_csv(RESULTS / "golub_cv" / d / "test34_metrics.csv")
                    for d in ("split", "split_bonus") if (RESULTS / "golub_cv" / d / "test34_metrics.csv").exists()])
    sp = sp.set_index("method")
    methods = [m for m in NAMES if (m, "balanced_accuracy") in s.index]
    metrics = ["accuracy", "balanced_accuracy", "precision", "recall", "specificity", "f1", "roc_auc"]
    cols = {}
    for metric in metrics:
        vals = {m: get(s, m, metric) for m in methods}
        cells = {m: f"{f3(vals[m])}$\\pm${get(s, m, metric, 'sd'):.3f}" for m in methods}
        if metric == "balanced_accuracy":
            cells = {m: f"{f3(vals[m])} [{get(s, m, metric, 'ci_lo'):.2f}, {min(1, get(s, m, metric, 'ci_hi')):.2f}]"
                     for m in methods}
        cols[metric] = bold_best(cells, vals)
    sec = {m: fo[fo.method == m].search_seconds.mean() for m in methods}
    test_ba = {m: float(sp.loc[m, "balanced_accuracy"]) if m in sp.index else np.nan for m in methods}
    err = {m: int(sp.loc[m, "fp"] + sp.loc[m, "fn"]) if m in sp.index else None for m in methods}
    test_cells = bold_best({m: (f"{f3(test_ba[m])} ({err[m]})" if err[m] is not None else "--")
                            for m in methods}, test_ba)
    lines = [r"\begin{table*}[!t]",
             r"\caption{Golub data: $5\times5$ nested CV on all 72 samples (mean $\pm$ SD over 25 outer "
             r"folds; balanced accuracy with the corrected 95\% CI~\cite{nadeau2003}) and the fixed 38/34 "
             r"split (balanced accuracy on the 34 test samples, errors in brackets). Search time is the mean "
             r"wall time of one inner search on the CPU. Best value per column in bold.}",
             r"\label{tab:golub}", r"\centering\scriptsize", r"\setlength{\tabcolsep}{3.2pt}",
             r"\begin{tabular}{@{}lccccccccc@{}}", r"\toprule",
             r"Method & Accuracy & Balanced acc.\ [95\% CI] & Precision & Recall & Specificity & F1 & "
             r"ROC-AUC & Search (s) & 38/34 test BA\\", r"\midrule"]
    for m in methods:
        if m == "mlp":
            lines.append(r"\midrule")
        lines.append(" & ".join([NAMES[m]] + [cols[x][m] for x in metrics] +
                                [f"{sec[m]:.0f}", test_cells[m]]) + r"\\")
    lines += [r"\bottomrule", r"\end{tabular}", r"\end{table*}"]
    for m in methods:
        key = NAMES[m].split(" ")[0].replace("-", "")
        macros[f"G{key}BA"] = f3(get(s, m, "balanced_accuracy"))
        macros[f"G{key}AUC"] = f3(get(s, m, "roc_auc"))
        macros[f"G{key}TestBA"] = f3(test_ba[m])
    return "\n".join(lines)


def tab_cohorts(macros: dict) -> str:
    sa, sm = summary("cohort_cv", "andersson"), summary("cohort_cv", "mile")
    methods = [m for m in NAMES if (m, "balanced_accuracy") in sa.index or (m, "balanced_accuracy") in sm.index]
    cols = {}
    for key, s in (("a", sa), ("m", sm)):
        for metric in ("balanced_accuracy", "roc_auc"):
            vals = {m: get(s, m, metric) for m in methods}
            cells = {m: (f"{f3(vals[m])}$\\pm${get(s, m, metric, 'sd'):.3f}"
                         if metric == "balanced_accuracy" and not np.isnan(vals[m]) else f3(vals[m]))
                     for m in methods}
            cols[(key, metric)] = bold_best(cells, vals)
    lines = [r"\begin{table}[!t]",
             r"\caption{Nested CV within the two other cohorts: Andersson $5\times5$, MILE $1\times5$ "
             r"(mean $\pm$ SD over outer folds). Same methods, grids and protocol as \tabref{tab:golub}.}",
             r"\label{tab:cohorts}", r"\centering\scriptsize", r"\setlength{\tabcolsep}{3pt}",
             r"\begin{tabular}{@{}lcccc@{}}", r"\toprule",
             r"& \multicolumn{2}{c}{Andersson ($n=121$)} & \multicolumn{2}{c}{MILE ($n=1{,}292$)}\\",
             r"\cmidrule(lr){2-3}\cmidrule(l){4-5}",
             r"Method & Bal.\ acc. & AUC & Bal.\ acc. & AUC\\", r"\midrule"]
    for m in methods:
        if m == "mlp":
            lines.append(r"\midrule")
        lines.append(" & ".join([NAMES[m]] + [cols[(k, x)][m] for k in "am"
                                              for x in ("balanced_accuracy", "roc_auc")]) + r"\\")
    lines += [r"\bottomrule", r"\end{tabular}", r"\end{table}"]
    for m in methods:
        key = NAMES[m].split(" ")[0].replace("-", "")
        macros[f"A{key}BA"] = f3(get(sa, m, "balanced_accuracy"))
        macros[f"M{key}BA"] = f3(get(sm, m, "balanced_accuracy"))
    return "\n".join(lines)


def tab_space() -> str:
    rows = [
        ("DT", "max depth; min leaf", r"\{1,2,3,none\}; \{1,2,4\}", "grid"),
        ("EN-LR", r"$C$; $\ell_1$ ratio", r"$10^{-3}$--$10^{2}$ (6, log); \{0,.1,.5,.9,1\}", "grid"),
        ("SVM", r"kernel; $C$; $\gamma$", r"lin., RBF; $10^{-5}$--$10^{3}$ (9); $10^{-5}$--$10^{-1}$ (5)", "grid"),
        ("RF", "trees; max feat.; min leaf", r"\{300,1000\}; \{$\sqrt{p}$,.1,.3\}; \{1,2,4\}", "random (20)"),
        ("MLP", r"hidden; $\alpha$ (L2)", r"(64), (256), (256,64); $10^{-4}$, $10^{-2}$, 1, 10", "random (20)"),
        ("AE + LR", "code size; $C$", r"\{8, 32\}; \{0.01, 1, 100\}", "grid"),
        ("TabPFN", "--", r"pretrained v2 weights, no tuning", "grid on $k$"),
    ]
    lines = [r"\begin{table}[!t]",
             r"\caption{Inner-loop search spaces (frozen before the locked data were opened). Every method "
             r"except the autoencoder also tunes the number of genes $k$ kept by SelectKBest: "
             r"10, 20, 50, 100, 200, 500, 1000, 2000, all (TabPFN: 50--500).}",
             r"\label{tab:space}", r"\centering\scriptsize", r"\setlength{\tabcolsep}{2.5pt}",
             r"\begin{tabular}{@{}llp{3.6cm}l@{}}", r"\toprule",
             r"Method & Parameters & Values & Search\\", r"\midrule"]
    lines += [" & ".join(r) + r"\\" for r in rows]
    lines += [r"\bottomrule", r"\end{tabular}", r"\end{table}"]
    return "\n".join(lines)


def other_macros(macros: dict) -> None:
    lk = json.loads((RESULTS / "leakage" / "dev38" / "summary.json").read_text())
    macros["LeakPermProper"] = f"{lk['proper']['perm_ba_mean']:.2f}"
    macros["LeakPermSel"] = f"{lk['selection_outside']['perm_ba_mean']:.2f}"
    macros["LeakPermTune"] = f"{lk['tuning_outside']['perm_ba_mean']:.2f}"
    macros["LeakPermBoth"] = f"{lk['both']['perm_ba_mean']:.2f}"
    macros["LeakNPerm"] = str(lk["proper"]["n_perm"])
    t = pd.read_csv(RESULTS / "transfer" / "metrics.csv")
    z = t[t.representation == "zscore"]
    macros["TransferFixedCollapsed"] = str(int(
        t[(t.representation == "fixed") & (t.method == "enlr")].balanced_accuracy.round(3).eq(0.5).sum()))
    gm = z[(z.train.isin(["golub", "mile"])) & (z.test.isin(["golub", "mile"]))
           & z.method.isin(["enlr", "svm", "rf"])]
    macros["TransferZGMmin"] = f"{gm.balanced_accuracy.min():.2f}"
    macros["TransferZGMmax"] = f"{gm.balanced_accuracy.max():.2f}"
    fx = t[(t.representation == "fixed") & t.method.isin(["enlr", "svm"]) & (t.balanced_accuracy.round(3) == 0.5)]
    macros["TransferFixedLinAUCmin"] = f"{fx.roc_auc[fx.roc_auc > 0.6].min():.2f}"
    macros["TransferFixedLinAUCmax"] = f"{fx.roc_auc.max():.2f}"
    b = RESULTS / "transfer_bonus" / "metrics.csv"
    if b.exists():
        bt = pd.read_csv(b).set_index(["train", "test", "method"])
        for (src, tgt), key in ((("andersson", "golub"), "AG"), (("andersson", "mile"), "AM")):
            macros[f"TransferMLP{key}"] = f3(bt.loc[(src, tgt, "mlp"), "balanced_accuracy"])
            if (src, tgt, "tabpfn") in bt.index:
                macros[f"TransferTabPFN{key}"] = f3(bt.loc[(src, tgt, "tabpfn"), "balanced_accuracy"])


# ---------------------------------------------------------------------------
# Supplementary tables
# ---------------------------------------------------------------------------
SHORT = {"dt": "DT", "enlr": "EN-LR", "svm": "SVM", "rf": "RF", "mlp": "MLP", "ae": "AE+LR", "tabpfn": "TabPFN"}
COH = {"golub": "Golub", "mile": "MILE", "andersson": "Andersson"}
REP = {"fixed": "fixed", "zscore": "z-score", "rank": "rank"}


def wrap(caption: str, label: str, spec: str, header: str, rows: list[str], star: bool = False) -> str:
    env = "table*" if star else "table"
    return "\n".join([rf"\begin{{{env}}}[!htbp]", rf"\caption{{{caption}}}", rf"\label{{{label}}}",
                      r"\centering\footnotesize", rf"\begin{{tabular}}{{{spec}}}", r"\toprule", header + r"\\",
                      r"\midrule", *[r + r"\\" for r in rows], r"\bottomrule", r"\end{tabular}", rf"\end{{{env}}}"])


def supp_search() -> str:
    s = pd.read_csv(RESULTS / "search_comparison" / "dev38" / "summary.csv")
    rows = [f"{SHORT[r.method]} & {r.search} & {r.ba_mean:.3f} [{r.ba_ci_lo:.2f}, {min(1, r.ba_ci_hi):.2f}] & "
            f"{r.auc_mean:.3f} & {r.inner_ba_mean:.3f} & {r.optimism:+.3f} & {r.seconds / 25:.0f}" for r in s.itertuples()]
    return wrap(r"Search strategies on Golub dev38 (interim grids, $5\times5$ nested CV). Optimism: inner minus "
                r"outer balanced accuracy. Time: mean seconds per outer fold.", "tab:s-search", "@{}llccccr@{}",
                "Method & Search & BA [95\\% CI] & AUC & Inner BA & Optimism & s/fold", rows)


def supp_preprocessing() -> str:
    s = pd.read_csv(RESULTS / "ablation" / "dev38" / "preprocessing.csv")
    names = {"default": "default (clip, FC filter, log$_2$, z-score)", "no_filter": "no fold-change filter",
             "variance_2000": "top-2000 variance instead of FC filter", "minmax": "min--max instead of z-score",
             "no_scaling": "no scaling", "pca": "PCA instead of SelectKBest"}
    rows = []
    for v, label in names.items():
        e = s[(s.method == "enlr") & (s.variant == v)].iloc[0]
        m = s[(s.method == "svm") & (s.variant == v)].iloc[0]
        rows.append(f"{label} & {e.ba_mean:.3f} & {e.auc_mean:.3f} & {m.ba_mean:.3f} & {m.auc_mean:.3f}")
    return wrap(r"Preprocessing ablation on Golub dev38 (balanced accuracy and AUC, $5\times5$ nested CV).",
                "tab:s-prep", "@{}lcccc@{}", "Variant & EN-LR BA & AUC & SVM BA & AUC", rows)


def supp_transfer() -> str:
    t = pd.read_csv(RESULTS / "transfer" / "metrics.csv")
    b = RESULTS / "transfer_bonus" / "metrics.csv"
    if b.exists():
        t = pd.concat([t, pd.read_csv(b)])
    rows = []
    for (src, tgt), g in t.groupby(["train", "test"], sort=False):
        for r in g.sort_values(["representation", "method"], key=lambda c: c.map(
                {**{k: i for i, k in enumerate(REP)}, **{k: i for i, k in enumerate(SHORT)}})).itertuples():
            cal = (f"{r.cal_intercept:.2f} & {r.cal_slope:.2f} & {r.oe_ratio:.2f}"
                   if not np.isnan(r.cal_intercept) else "-- & -- & --")
            rows.append(f"{COH[src]}$\\rightarrow${COH[tgt]} & {REP[r.representation]} & {SHORT[r.method]} & "
                        f"{r.balanced_accuracy:.3f} [{r.ba_lo:.2f}, {r.ba_hi:.2f}] & {r.roc_auc:.3f} & {cal}")
    return "\n".join([r"\begin{longtable}{@{}lllcccccc@{}}",
                      r"\caption{All transfer results on the whole target: balanced accuracy with 95\% bootstrap CI, "
                      r"ROC-AUC, and for probabilistic models the calibration intercept, slope and observed/expected "
                      r"AML ratio. Bonus models were run with the cohort z-score only.}\label{tab:s-transfer}\\",
                      r"\toprule", r"Direction & Repr. & Method & BA [95\% CI] & AUC & Int. & Slope & O/E\\",
                      r"\midrule\endhead", *[x + r"\\" for x in rows], r"\bottomrule", r"\end{longtable}"])


def supp_bonus_tests() -> str:
    rows = []
    for group, name, label in (("golub_cv", "dev38", "Golub dev38"), ("golub_cv", "all72", "Golub all72"),
                               ("cohort_cv", "andersson", "Andersson"), ("cohort_cv", "mile", "MILE")):
        f = RESULTS / group / f"{name}_bonus" / "bonus_vs_main.csv"
        if not f.exists():
            continue
        for r in pd.read_csv(f).itertuples():
            rows.append(f"{label} & {SHORT[r.a]} vs.\\ {SHORT[r.b]} & {r.diff:+.3f} & {r.t:.2f} & {r.p:.3f} & {r.p_holm:.3f}")
    return wrap(r"Bonus models against EN-LR and SVM on the shared outer folds: difference in balanced accuracy, "
                r"corrected resampled $t$, and Holm-adjusted $p$ (over the bonus comparisons of each cohort).",
                "tab:s-bonus", "@{}llcccc@{}", "Cohort & Comparison & $\\Delta$BA & $t$ & $p$ & $p_\\mathrm{Holm}$", rows)


def supp_transfer_bonus_tests() -> str:
    f = RESULTS / "transfer_bonus" / "bonus_vs_main.csv"
    rows = [f"{COH[r.train]}$\\rightarrow${COH[r.test]} & {SHORT[r.a]} vs.\\ {SHORT[r.b]} & {r.diff:+.3f} "
            f"[{r.lo:.2f}, {r.hi:.2f}] & {r.p_holm:.3f}" for r in pd.read_csv(f).itertuples()]
    return wrap(r"Bonus models against EN-LR and SVM in transfer (cohort z-score): paired bootstrap of the "
                r"balanced-accuracy difference on the target, Holm-adjusted over all comparisons in the table.",
                "tab:s-tbonus", "@{}llcc@{}", "Direction & Comparison & $\\Delta$BA [95\\% CI] & $p_\\mathrm{Holm}$", rows)


def supp_genes(top: int = 20) -> str:
    cols = []
    for c in ("golub", "andersson", "mile"):
        g = pd.read_csv(RESULTS / "interpretability" / f"{c}_enlr_genes.csv").dropna(subset=["gene"])
        g = g.drop_duplicates("gene").head(top)
        cols.append([f"{r.gene} ({r.mean_coef:+.3f}, {r.selected_folds})" for r in g.itertuples()])
    rows = [f"{i + 1} & " + " & ".join(c[i] if i < len(c) else "" for c in cols) for i in range(top)]
    return wrap(r"Top genes of EN-LR per cohort: mean coefficient over the outer folds (positive: higher in AML) "
                r"and the number of folds in which the gene was selected.", "tab:s-genes", "@{}rlll@{}",
                "& Golub (25 folds) & Andersson (25 folds) & MILE (5 folds)", rows, star=True)


def supp_lock_log() -> str:
    log = json.loads((RESULTS / "locked_test_log.json").read_text(encoding="utf-8"))
    rows = []
    for e in log:
        d = e.get("detail")
        d = ", ".join(SHORT.get(x, x) for x in d) if isinstance(d, list) else str(d)
        d = d.replace("_", r"\_").replace("&", r"\&")
        rows.append(f"{e['time'].replace('T', ' ')} & \\texttt{{{e['script'].replace('_', chr(92) + '_')}}} & "
                    f"{e.get('mode', '')} & {d}")
    return "\n".join([r"\begin{longtable}{@{}p{2.4cm}p{3.4cm}p{1.0cm}p{7.8cm}@{}}",
                      r"\caption{Every read of the locked Golub samples (\texttt{results/locked\_test\_log.json}).}"
                      r"\label{tab:s-lock}\\", r"\toprule", r"Time & Script & Mode & Detail\\", r"\midrule\endhead",
                      *[x + r"\\" for x in rows], r"\bottomrule", r"\end{longtable}"])


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    macros: dict[str, str] = {}
    (OUT / "tab_golub.tex").write_text(tab_golub(macros) + "\n", encoding="utf-8")
    (OUT / "tab_cohorts.tex").write_text(tab_cohorts(macros) + "\n", encoding="utf-8")
    (OUT / "tab_space.tex").write_text(tab_space() + "\n", encoding="utf-8")
    for name, fn in (("supp_search", supp_search), ("supp_prep", supp_preprocessing),
                     ("supp_transfer", supp_transfer), ("supp_bonus", supp_bonus_tests),
                     ("supp_tbonus", supp_transfer_bonus_tests), ("supp_genes", supp_genes),
                     ("supp_lock", supp_lock_log)):
        (OUT / f"{name}.tex").write_text(fn() + "\n", encoding="utf-8")
    other_macros(macros)
    body = "% AUTO-GENERATED by final/scripts/make_paper_tables.py -- do not edit\n" + "".join(
        f"\\newcommand{{\\{k}}}{{{v}}}\n" for k, v in sorted(macros.items()))
    (OUT / "numbers.tex").write_text(body, encoding="utf-8")
    print(body)


if __name__ == "__main__":
    main()
