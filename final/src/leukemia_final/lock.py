"""Access to the Golub data under the locked-test rule.

``dev38`` returns only the 38 training samples. ``all72`` returns all 72
samples, so it includes the 34 independent ones; it needs an explicit
``open_locked`` flag and every such call is logged.
"""
from __future__ import annotations

import json
from datetime import datetime

from leukemia.data import load_golub

from .paths import LOCK_LOG, RESULTS

MODES = ("dev38", "all72")


def log_unlock(script: str, mode: str, detail) -> None:
    RESULTS.mkdir(parents=True, exist_ok=True)
    log = json.loads(LOCK_LOG.read_text()) if LOCK_LOG.exists() else []
    log.append({"time": datetime.now().isoformat(timespec="seconds"), "dataset": "Golub 34",
                "script": script, "mode": mode, "detail": detail})
    LOCK_LOG.write_text(json.dumps(log, indent=1))


def golub(mode: str, open_locked: bool, script: str, detail=None):
    """Return (Dataset, X, y) for the requested mode, enforcing the lock."""
    if mode not in MODES:
        raise ValueError(mode)
    ds = load_golub()
    if mode == "dev38":
        keep = (ds.meta["split"] == "train").to_numpy()
        return ds, ds.X[keep], ds.y[keep]
    if not open_locked:
        raise SystemExit(f"--mode {mode} uses the locked 34 test samples; add --open-locked-test "
                         "once the protocol is frozen")
    log_unlock(script, mode, detail)
    return ds, ds.X, ds.y
