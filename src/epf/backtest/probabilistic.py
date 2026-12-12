"""Probabilistic forecasts: online conformal calibration and scoring rules.

Two ways to get a predictive distribution for day D, both point-in-time:

* ``conformal_from_point``: any point forecast (e.g. LEAR) + empirical quantiles of its own
  recent errors, per local hour of the day;
* ``conformalize_quantiles``: conformalized quantile regression (CQR, Romano et al. 2019)
  that widens or narrows a model's central intervals so that their recent coverage is right.

Both look only at days before D: the actual prices of D-1 are published on D-2, before the
gate closure for D, so the errors of past forecasts are legitimately known.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from epf.models.gbm import QUANTILES, qcol

WINDOW_DAYS = 56
MIN_DAYS = 28


def _past_days(days: pd.DatetimeIndex, d: pd.Timestamp, window: int) -> pd.DatetimeIndex:
    return days[(days < d) & (days >= d - pd.Timedelta(days=window))]


def conformal_from_point(
    results: pd.DataFrame,
    model: str,
    quantiles=QUANTILES,
    window: int = WINDOW_DAYS,
    min_days: int = MIN_DAYS,
) -> pd.DataFrame:
    """Quantiles = point forecast + empirical quantiles of recent errors (same local hour)."""
    r = results[results["model"] == model][["ts_utc", "day", "y", "yhat"]].copy()
    r["hour"] = r["ts_utc"].dt.tz_convert("Europe/Warsaw").dt.hour
    r["err"] = r["y"] - r["yhat"]
    days = pd.DatetimeIndex(sorted(r["day"].unique()))
    by_day = dict(tuple(r.groupby("day")))
    out = []
    for d in days:
        past = _past_days(days, d, window)
        if len(past) < min_days:
            continue
        hist = r[r["day"].isin(past)]
        # Finite-sample (conformal) correction: push the levels slightly away from the median.
        n = hist.groupby("hour").size().min()
        levels = [min(1.0, max(0.0, 0.5 + (q - 0.5) * (n + 1) / n)) for q in quantiles]
        qs = hist.groupby("hour")["err"].quantile(levels).unstack()
        qs.columns = list(quantiles)
        x = by_day[d].copy()
        for q in quantiles:
            x[qcol(q)] = x["yhat"].to_numpy() + qs.loc[x["hour"], q].to_numpy()
        out.append(x)
    res = pd.concat(out, ignore_index=True).drop(columns=["hour", "err"])
    res["yhat"] = res[qcol(0.5)]  # the conformal median also corrects a biased point forecast
    res["model"] = f"{model}_conformal"
    return res


def conformalize_quantiles(
    results: pd.DataFrame,
    model: str,
    quantiles=QUANTILES,
    window: int = WINDOW_DAYS,
    min_days: int = MIN_DAYS,
) -> pd.DataFrame:
    """CQR: for every symmetric pair (q, 1-q) shift both ends by the (1-2q) quantile of the
    recent conformity scores max(lo - y, y - hi). The median is left unchanged."""
    cols = [qcol(q) for q in quantiles]
    r = results[results["model"] == model][["ts_utc", "day", "y", "yhat", *cols]].copy()
    days = pd.DatetimeIndex(sorted(r["day"].unique()))
    pairs = [(q, 1 - q) for q in quantiles if q < 0.5 and (1 - q) in np.round(quantiles, 6)]
    by_day = dict(tuple(r.groupby("day")))
    out = []
    for d in days:
        past = _past_days(days, d, window)
        if len(past) < min_days:
            continue
        hist = r[r["day"].isin(past)]
        x = by_day[d].copy()
        for lo, hi in pairs:
            lo_c, hi_c = qcol(lo), qcol(round(hi, 6))
            score = np.maximum(hist[lo_c] - hist["y"], hist["y"] - hist[hi_c]).to_numpy()
            n = len(score)
            level = min(1.0, (1 - 2 * lo) * (n + 1) / n)
            c = np.quantile(score, level)
            x[lo_c] = x[lo_c] - c
            x[hi_c] = x[hi_c] + c
        x[cols] = np.sort(x[cols].to_numpy(), axis=1)
        out.append(x)
    res = pd.concat(out, ignore_index=True)
    res["model"] = f"{model}_cqr"
    return res


# --- scoring --------------------------------------------------------------------------------
def pinball(y: np.ndarray, Q: np.ndarray, quantiles) -> np.ndarray:
    """Pinball loss per observation, averaged over the quantile levels."""
    y = np.asarray(y, float)[:, None]
    q = np.asarray(quantiles, float)[None, :]
    diff = y - np.asarray(Q, float)
    return np.mean(np.maximum(q * diff, (q - 1) * diff), axis=1)


def prob_summary(results: pd.DataFrame, quantiles=QUANTILES) -> pd.DataFrame:
    """Pinball loss (≈ CRPS / 2 on a quantile grid), interval coverage and width per model,
    on the periods that every model in ``results`` forecast."""
    cols = [qcol(q) for q in quantiles]
    r = results.dropna(subset=cols)
    common = r.groupby("ts_utc")["model"].nunique()
    common = common[common == r["model"].nunique()].index
    r = r[r["ts_utc"].isin(common)]
    rows = {}
    for m, g in r.groupby("model"):
        Q, y = g[cols].to_numpy(), g["y"].to_numpy()
        row = {"pinball": pinball(y, Q, quantiles).mean()}
        row["CRPS≈"] = 2 * row["pinball"]
        for lo in [q for q in quantiles if q < 0.5]:
            hi = round(1 - lo, 6)
            if hi in np.round(quantiles, 6):
                lo_c, hi_c = qcol(lo), qcol(hi)
                nominal = round(100 * (1 - 2 * lo))
                inside = (g["y"] >= g[lo_c]) & (g["y"] <= g[hi_c])
                row[f"cover {nominal}%"] = 100 * inside.mean()
                row[f"width {nominal}%"] = (g[hi_c] - g[lo_c]).mean()
        rows[m] = row
    out = pd.DataFrame(rows).T.sort_values("pinball")
    out.attrs["n_days"] = r["day"].nunique()
    return out


def daily_pinball(results: pd.DataFrame, quantiles=QUANTILES) -> pd.DataFrame:
    """Mean pinball loss per day and model, for Diebold-Mariano tests on probabilistic skill."""
    cols = [qcol(q) for q in quantiles]
    r = results.dropna(subset=cols).copy()
    r["loss"] = pinball(r["y"].to_numpy(), r[cols].to_numpy(), quantiles)
    return r.pivot_table(index="day", columns="model", values="loss").dropna()
