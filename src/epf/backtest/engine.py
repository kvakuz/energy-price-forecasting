"""Rolling-origin backtest: forecast one delivery day at a time, as in real operation.

For every test day D the model is (re)fitted on days strictly before D only, then predicts
all periods of D from D's feature rows. Because every feature is point-in-time
(see epf.features.build), this is exactly the information available at the gate closure.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Protocol

import numpy as np
import pandas as pd

from epf.features.build import TARGET


class Model(Protocol):
    name: str

    def fit(self, train: pd.DataFrame) -> None: ...

    def predict(self, day: pd.DataFrame) -> np.ndarray: ...


def run(
    model: Model,
    data: pd.DataFrame,
    test_days: Iterable[pd.Timestamp],
    *,
    window_days: int | None = None,
    refit_every: int = 1,
    n_jobs: int = 1,
    log: Callable[[str], None] | None = None,
) -> pd.DataFrame:
    """Return one row per test period: ts_utc, day, y, yhat, model.

    With ``n_jobs > 1`` the test days are split into contiguous chunks run in parallel
    processes. Each day is still fitted only on its own past, so results are identical.
    """
    days = pd.DatetimeIndex(sorted(set(test_days)))
    if n_jobs > 1 and len(days) > n_jobs:
        from joblib import Parallel, delayed

        # Many small contiguous chunks: balanced load and visible progress (verbose).
        chunks = [c for c in np.array_split(days, n_jobs * 6) if len(c)]
        parts = Parallel(n_jobs=n_jobs, verbose=5 if log else 0)(
            delayed(run)(model, data, c, window_days=window_days, refit_every=refit_every)
            for c in chunks
        )
        return pd.concat(parts, ignore_index=True)
    by_day = dict(tuple(data.groupby("day")))
    out = []
    for i, d in enumerate(days):
        if d not in by_day:
            continue
        if i % refit_every == 0:
            train = data[data["day"] < d]
            if window_days is not None:
                train = train[train["day"] >= d - pd.Timedelta(days=window_days)]
            model.fit(train)
        x = by_day[d]
        # The model only sees the feature columns of day D, never its target.
        yhat = np.asarray(model.predict(x.drop(columns=TARGET)), dtype=float)
        out.append(
            pd.DataFrame(
                {"ts_utc": x["ts_utc"], "day": d, "y": x[TARGET], "yhat": yhat, "model": model.name}
            )
        )
        if log and (i + 1) % 50 == 0:
            log(f"{model.name}: {i + 1}/{len(days)} days")
    if not out:
        return pd.DataFrame(columns=["ts_utc", "day", "y", "yhat", "model"])
    return pd.concat(out, ignore_index=True)
