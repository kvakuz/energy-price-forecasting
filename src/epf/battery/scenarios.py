"""Joint price scenarios for a delivery day from marginal quantile forecasts.

Quantile forecasts describe each quarter-hour separately, but a battery profits from the
*difference* between hours, so the scenarios must keep realistic intraday dependence.
We use an empirical copula (the 'Schaake shuffle', Clark et al. 2004):

1. for each of the last ``n`` days, compute the probability integral transform (PIT)
   u_t = F_t(y_t): where the actual price fell inside that day's forecast distribution;
2. scenario k for day D re-uses the PIT pattern of past day k: p_tk = F_Dt^{-1}(u_tk).

Only past days are used: their prices were published before the gate closure for D.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from epf.models.gbm import QUANTILES, qcol

U_CLIP = (0.005, 0.995)


def _knots(Q: np.ndarray, quantiles=QUANTILES) -> tuple[np.ndarray, np.ndarray]:
    """Add linearly extrapolated tails so that the inverse CDF covers U_CLIP."""
    q = np.asarray(quantiles, float)
    lo = Q[:, :1] - (Q[:, 1:2] - Q[:, :1]) * (q[0] - U_CLIP[0]) / (q[1] - q[0])
    hi = Q[:, -1:] + (Q[:, -1:] - Q[:, -2:-1]) * (U_CLIP[1] - q[-1]) / (q[-1] - q[-2])
    return np.r_[U_CLIP[0], q, U_CLIP[1]], np.hstack([lo, Q, hi])


def inverse_cdf(Q: np.ndarray, u: np.ndarray, quantiles=QUANTILES) -> np.ndarray:
    """Q: (T, n_quantiles) forecast quantiles; u: (T, K) probabilities -> (T, K) prices."""
    levels, X = _knots(np.asarray(Q, float), quantiles)
    u = np.clip(u, *U_CLIP)
    return np.vstack([np.interp(u[t], levels, X[t]) for t in range(len(X))])


def pit(Q: np.ndarray, y: np.ndarray, quantiles=QUANTILES) -> np.ndarray:
    """Probability integral transform of the outcomes y (T,) under the forecasts Q."""
    levels, X = _knots(np.asarray(Q, float), quantiles)
    return np.array([np.interp(y[t], X[t], levels) for t in range(len(X))])


def pit_table(forecasts: pd.DataFrame, quantiles=QUANTILES) -> pd.DataFrame:
    """days x local quarter-hour slot table of PIT values of one model's past forecasts."""
    cols = [qcol(q) for q in quantiles]
    f = forecasts.dropna(subset=cols).copy()
    f["u"] = pit(f[cols].to_numpy(), f["y"].to_numpy(), quantiles)
    loc = f["ts_utc"].dt.tz_convert("Europe/Warsaw")
    f["slot"] = loc.dt.hour * 60 + loc.dt.minute
    table = f.pivot_table(index="day", columns="slot", values="u", aggfunc="mean")
    # Spring DST day has no 02:00-02:59: borrow the neighbouring quarter-hours.
    return table.reindex(columns=range(0, 1440, 15)).ffill(axis=1).bfill(axis=1)


def scenarios(
    day_forecast: pd.DataFrame, pits: pd.DataFrame, n: int = 56, quantiles=QUANTILES
) -> np.ndarray:
    """(T, K) price scenarios for one day from its quantile forecast and the PIT patterns of
    the ``n`` days before it."""
    d = day_forecast["day"].iloc[0]
    past = pits[pits.index < d].tail(n)
    if past.empty:
        raise ValueError(f"no past PIT patterns before {d:%Y-%m-%d}")
    loc = day_forecast["ts_utc"].dt.tz_convert("Europe/Warsaw")
    slots = (loc.dt.hour * 60 + loc.dt.minute).to_numpy()
    U = past[slots].to_numpy().T  # (T, K)
    Q = day_forecast[[qcol(q) for q in quantiles]].to_numpy()
    return inverse_cdf(Q, U, quantiles)
