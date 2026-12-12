"""Error metrics and the Diebold-Mariano test for day-ahead forecasts."""

from __future__ import annotations

import numpy as np
import pandas as pd
from scipy import stats


def mae(y, yhat) -> float:
    return float(np.mean(np.abs(np.asarray(y) - np.asarray(yhat))))


def rmse(y, yhat) -> float:
    return float(np.sqrt(np.mean((np.asarray(y) - np.asarray(yhat)) ** 2)))


def smape(y, yhat) -> float:
    """Symmetric MAPE in percent; periods where both are 0 are skipped."""
    y, yhat = np.asarray(y, float), np.asarray(yhat, float)
    denom = (np.abs(y) + np.abs(yhat)) / 2
    ok = denom > 0
    return float(100 * np.mean(np.abs(y - yhat)[ok] / denom[ok]))


def summary(results: pd.DataFrame, reference: str | None = None) -> pd.DataFrame:
    """MAE, RMSE, sMAPE per model on the periods all models forecast; rMAE vs ``reference``."""
    wide = results.pivot_table(index="ts_utc", columns="model", values="yhat")
    y = results.drop_duplicates("ts_utc").set_index("ts_utc")["y"].loc[wide.index]
    wide = wide.dropna()
    y = y.loc[wide.index]
    rows = {
        m: {"MAE": mae(y, wide[m]), "RMSE": rmse(y, wide[m]), "sMAPE %": smape(y, wide[m])}
        for m in wide.columns
    }
    out = pd.DataFrame(rows).T
    if reference is not None:
        out["rMAE"] = out["MAE"] / out.loc[reference, "MAE"]
    out.attrs["n_periods"] = len(wide)
    out.attrs["n_days"] = results.loc[results["ts_utc"].isin(wide.index), "day"].nunique()
    return out.sort_values("MAE")


def daily_loss(results: pd.DataFrame, power: int = 1) -> pd.DataFrame:
    """Mean |error|^power per delivery day and model (days x models)."""
    r = results.assign(loss=(results["y"] - results["yhat"]).abs() ** power)
    return r.pivot_table(index="day", columns="model", values="loss", aggfunc="mean").dropna()


def newey_west_var(d: np.ndarray, lags: int | None = None) -> float:
    """HAC (Newey-West) variance of the mean of ``d``."""
    d = np.asarray(d, float) - np.mean(d)
    n = len(d)
    lags = int(np.floor(4 * (n / 100) ** (2 / 9))) if lags is None else lags
    gamma0 = d @ d / n
    s = gamma0
    for k in range(1, lags + 1):
        w = 1 - k / (lags + 1)
        s += 2 * w * (d[k:] @ d[:-k]) / n
    return float(s / n)


def dm_test(loss_a: np.ndarray, loss_b: np.ndarray) -> tuple[float, float]:
    """Diebold-Mariano test on daily losses. H1: model A is more accurate than model B.

    Uses the 'multivariate' variant common in electricity price forecasting: one loss per
    day (averaged over the day's periods), which removes the strong intraday correlation.
    Returns (DM statistic, one-sided p-value). Small p => A significantly better.
    """
    d = np.asarray(loss_a, float) - np.asarray(loss_b, float)
    stat = float(np.mean(d) / np.sqrt(newey_west_var(d)))
    return stat, float(stats.norm.cdf(stat))


def dm_matrix(results: pd.DataFrame, power: int = 1) -> pd.DataFrame:
    """p-values: entry (row A, column B) tests 'A is more accurate than B'."""
    loss = daily_loss(results, power)
    models = list(loss.columns)
    p = pd.DataFrame(np.nan, index=models, columns=models)
    for a in models:
        for b in models:
            if a != b:
                p.loc[a, b] = dm_test(loss[a].to_numpy(), loss[b].to_numpy())[1]
    return p
