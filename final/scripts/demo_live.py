"""Short live demonstration for the video (about 2-3 minutes on a CPU).

Runs the frozen pipeline on the 38 Golub training samples only (the locked 34
are not read) and writes nothing to final/results/:

1. nested CV with one outer seed (5 outer folds) for the linear-kernel SVM,
   printing the inner choice and the outer score of each fold;
2. the leakage contrast on shuffled labels: the proper nested protocol against
   gene selection on all samples before the CV (a few permutations).

    python final/scripts/demo_live.py
    python final/scripts/demo_live.py --n-perm 5
"""
from __future__ import annotations

import argparse
import json
import sys
import time
import warnings
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
import leukemia_final  # noqa: E402,F401
from leukemia_final.evaluation import nested_cv  # noqa: E402
from leukemia_final.lock import golub  # noqa: E402
from leukemia_final.models import METHODS  # noqa: E402
from run_leakage import run  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--n-perm", type=int, default=3)
    args = ap.parse_args()
    warnings.filterwarnings("ignore")

    _, X, y = golub("dev38", open_locked=False, script="demo_live.py")
    print(f"Golub training samples: {len(y)} ({int((y == 0).sum())} ALL, {int(y.sum())} AML), "
          f"{X.shape[1]} probes\n")

    print("1) Nested CV, linear SVM, outer seed 42 (every step refitted inside each training fold)")
    t0 = time.perf_counter()
    f, _ = nested_cv(X, y, METHODS["svm"], seeds=[42])
    for r in f.itertuples():
        p = json.loads(r.best_params)
        print(f"   fold {r.fold}: inner choice k={p.get('select__k')}, C={p.get('clf__C')}, "
              f"kernel={p.get('clf__kernel')}  ->  outer BA {r.balanced_accuracy:.3f}, AUC {r.roc_auc:.3f}")
    print(f"   mean outer BA {f.balanced_accuracy.mean():.3f}  ({time.perf_counter() - t0:.0f} s)\n")

    print(f"2) Shuffled labels ({args.n_perm} permutations): a model should score about 0.5")
    rng = np.random.default_rng(0)
    res = {"proper": [], "selection_outside": []}
    for i in range(args.n_perm):
        yp = rng.permutation(y.to_numpy())
        for protocol in res:
            res[protocol].append(run(X, yp, protocol, seeds=[42]).balanced_accuracy.mean())
        print(f"   permutation {i + 1}: proper {res['proper'][-1]:.2f}   "
              f"genes chosen before CV {res['selection_outside'][-1]:.2f}")
    print(f"   mean: proper {np.mean(res['proper']):.2f}, genes chosen before CV "
          f"{np.mean(res['selection_outside']):.2f}")


if __name__ == "__main__":
    main()
