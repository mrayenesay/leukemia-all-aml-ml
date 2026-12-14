"""Golub models: nested CV and the fixed 38/34 split (guide 6.3).

Modes
-----
dev38   nested CV on the 38 training samples only. Used while the pipeline is
        being built; the 34 independent samples stay unseen.
all72   nested CV on all 72 samples (guide 6.3b).
split   tune on the 38 training samples, evaluate once on the 34 (guide 6.3a).

``all72`` and ``split`` use the 34 locked samples, so they run only with
``--open-locked-test``; every such run is appended to
``final/results/locked_test_log.json``. Run them once, after the protocol is frozen.

    python final/scripts/run_golub_cv.py                       # dev38, all methods
    python final/scripts/run_golub_cv.py --methods enlr svm    # subset
    python final/scripts/run_golub_cv.py --methods mlp ae      # bonus models -> <mode>_bonus/
"""
from __future__ import annotations

import argparse
import json
import sys
import warnings
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import leukemia_final  # noqa: E402,F401  (makes the interim package importable)
from leukemia.config import SEED  # noqa: E402
from leukemia.data import load_golub  # noqa: E402
from leukemia_final.bonus import ALL_METHODS, BONUS  # noqa: E402
from leukemia_final.evaluation import (METRICS, _param_to_json, bonus_vs_main,  # noqa: E402
                                       classification_metrics, decision_score, merge_methods,
                                       run_and_save)
from leukemia_final.lock import log_unlock  # noqa: E402
from leukemia_final.models import METHODS, make_search  # noqa: E402
from leukemia_final.paths import RESULTS  # noqa: E402


def run_split(ds, methods, out: Path, keep_other_methods: bool = False) -> None:
    tr = (ds.meta["split"] == "train").to_numpy()
    Xtr, ytr = ds.X.to_numpy()[tr], ds.y.to_numpy()[tr]
    Xte, yte = ds.X.to_numpy()[~tr], ds.y.to_numpy()[~tr]
    rows, preds = [], []
    for key in methods:
        search = make_search(ALL_METHODS[key], SEED)
        search.fit(Xtr, ytr)
        best = search.best_estimator_
        pred, score = best.predict(Xte), decision_score(best, Xte)
        rows.append({"method": key, **classification_metrics(yte, pred, score),
                     "inner_balanced_accuracy": search.best_score_,
                     "best_params": json.dumps(search.best_params_, default=_param_to_json)})
        preds += [{"method": key, "sample": i, "y": int(t), "pred": int(p), "score": float(s)}
                  for i, t, p, s in zip(ds.X.index[~tr], yte, pred, score)]
    table, preds = pd.DataFrame(rows), pd.DataFrame(preds)
    if keep_other_methods:
        table = merge_methods(out / "test34_metrics.csv", table, methods)
        preds = merge_methods(out / "test34_predictions.csv", preds, methods)
    table.to_csv(out / "test34_metrics.csv", index=False)
    preds.to_csv(out / "test34_predictions.csv", index=False)
    print(table.set_index("method")[METRICS].round(3).to_string())


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--mode", choices=["dev38", "all72", "split"], default="dev38")
    ap.add_argument("--methods", nargs="+", choices=list(ALL_METHODS), default=list(METHODS),
                    help="main methods, or bonus methods only (written to <mode>_bonus/)")
    ap.add_argument("--open-locked-test", action="store_true",
                    help="required for all72 and split (uses the 34 independent samples)")
    args = ap.parse_args()
    if args.mode != "dev38" and not args.open_locked_test:
        ap.error(f"--mode {args.mode} uses the locked 34 test samples; add --open-locked-test "
                 "once the protocol is frozen")
    # saga warns when the strongest-penalty fits stop early; those candidates lose anyway
    warnings.filterwarnings("ignore", message=".*max_iter was reached.*")

    bonus = [m in BONUS for m in args.methods]
    if any(bonus) and not all(bonus):
        ap.error("run the bonus methods separately from the main methods")
    ds = load_golub()
    out = RESULTS / "golub_cv" / (f"{args.mode}_bonus" if all(bonus) else args.mode)
    out.mkdir(parents=True, exist_ok=True)
    if args.mode != "dev38":
        log_unlock("run_golub_cv.py", args.mode, args.methods)
    print(f"[cv] mode {args.mode}, methods {args.methods}", flush=True)
    if args.mode == "split":
        run_split(ds, args.methods, out, keep_other_methods=all(bonus))
        return
    keep = ds.meta["split"] == "train" if args.mode == "dev38" else slice(None)
    run_and_save(ds.X[keep], ds.y[keep], args.methods, out, keep_other_methods=all(bonus))
    main_dir = RESULTS / "golub_cv" / args.mode
    if all(bonus) and (main_dir / "folds.csv").exists():
        cmp = bonus_vs_main(main_dir, out)
        cmp.to_csv(out / "bonus_vs_main.csv", index=False)
        print(cmp.round(3).to_string(index=False))
    print(f"[cv] wrote {out.relative_to(RESULTS.parents[1])}")


if __name__ == "__main__":
    main()
