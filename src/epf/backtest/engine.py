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
    anchor: pd.Timestamp | None = None,
) -> pd.DataFrame:
    """Return one row per test period: ts_utc, day, y, yhat, model (+ quantile columns).

    The model is refitted every ``refit_every`` days, counted from ``anchor`` (default: the
    first test day), on the data before the refit day; between refits it reuses that fit.
    ``predict`` may return an array (point forecast) or a DataFrame with a ``yhat`` column
    and extra columns such as quantiles, which are kept.

    With ``n_jobs > 1`` the test days are split into contiguous chunks run in parallel
    processes. The refit schedule depends only on ``anchor``, so results are identical.
    """
    days = pd.DatetimeIndex(sorted(set(test_days)))
    if len(days) == 0:
        return pd.DataFrame(columns=["ts_utc", "day", "y", "yhat", "model"])
    anchor = days[0] if anchor is None else anchor
    if n_jobs > 1 and len(days) > n_jobs:
        from joblib import Parallel, delayed

        # Contiguous chunks that never split a refit group (days sharing one fit), so every
        # fit happens exactly once; many chunks for balanced load and visible progress.
        refit_days = days - pd.to_timedelta((days - anchor).days % refit_every, unit="D")
        groups = [days[refit_days == r] for r in pd.unique(refit_days)]
        chunks = [
            pd.DatetimeIndex(np.concatenate(g))
            for g in np.array_split(np.array(groups, dtype=object), min(len(groups), n_jobs * 6))
            if len(g)
        ]
        parts = Parallel(n_jobs=n_jobs, verbose=5 if log else 0)(
            delayed(run)(
                model, data, c, window_days=window_days, refit_every=refit_every, anchor=anchor
            )
            for c in chunks
        )
        return pd.concat(parts, ignore_index=True)
    by_day = dict(tuple(data.groupby("day")))
    out = []
    fitted_on = None
    for i, d in enumerate(days):
        if d not in by_day:
            continue
        refit_day = d - pd.Timedelta(days=(d - anchor).days % refit_every)
        if refit_day != fitted_on:
            train = data[data["day"] < refit_day]
            if window_days is not None:
                train = train[train["day"] >= refit_day - pd.Timedelta(days=window_days)]
            model.fit(train)
            fitted_on = refit_day
        x = by_day[d]
        # The model only sees the feature columns of day D, never its target.
        pred = model.predict(x.drop(columns=TARGET))
        frame = pd.DataFrame(
            {"ts_utc": x["ts_utc"].to_numpy(), "day": d, "y": x[TARGET].to_numpy()}
        )
        if isinstance(pred, pd.DataFrame):
            frame = pd.concat([frame, pred.reset_index(drop=True).astype(float)], axis=1)
        else:
            frame["yhat"] = np.asarray(pred, dtype=float)
        frame["model"] = model.name
        out.append(frame)
        if log and (i + 1) % 50 == 0:
            log(f"{model.name}: {i + 1}/{len(days)} days")
    if not out:
        return pd.DataFrame(columns=["ts_utc", "day", "y", "yhat", "model"])
    return pd.concat(out, ignore_index=True)
