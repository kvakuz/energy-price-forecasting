"""Run the stage-3 backtest for all benchmark models and store the forecasts.

``uv run epf backtest`` -> data/results/forecasts.parquet
"""

from __future__ import annotations

import os
import time
from collections.abc import Callable

import pandas as pd

from epf.backtest import engine
from epf.data import store
from epf.features.build import build
from epf.models.baselines import NaiveLag, NaiveWeekly
from epf.models.lear import LEAR

RESULTS_DIR = store.DATA_DIR / "results"
TEST_START = pd.Timestamp("2025-07-01")  # first day with a full 364-day LEAR window
LEAR_WINDOW_DAYS = 364


def feature_table() -> pd.DataFrame:
    return build(store.load("pse_price"), store.load("pse_actuals"), store.load("weather_forecast"))


def model_specs(n_jobs: int) -> dict[str, tuple[Callable, dict]]:
    """name -> (model factory, engine options)."""
    from epf.models.gbm import LGBMQuantile

    return {
        "naive_d1": (lambda: NaiveLag(1), {}),
        "naive_d7": (lambda: NaiveLag(7), {}),
        "naive_weekly": (NaiveWeekly, {}),
        "lear": (LEAR, {"window_days": LEAR_WINDOW_DAYS, "n_jobs": n_jobs}),
        # Expanding window, weekly refit: 7 quantile models per fit.
        "lgbm": (LGBMQuantile, {"refit_every": 7, "n_jobs": n_jobs}),
    }


def run_all(
    start: pd.Timestamp = TEST_START,
    end: pd.Timestamp | None = None,
    n_jobs: int | None = None,
    models: list[str] | None = None,
    log: Callable[[str], None] = print,
) -> pd.DataFrame:
    """Backtest ``models`` (default: all) and merge them into the stored forecasts, replacing
    earlier rows of the same models."""
    data = feature_table()
    end = end or data["day"].max()
    days = pd.date_range(start, end, freq="D")
    n_jobs = n_jobs or max(1, (os.cpu_count() or 2) - 1)
    specs = model_specs(n_jobs)
    names = models or list(specs)
    results = []
    for name in names:
        factory, kw = specs[name]
        t = time.time()
        results.append(engine.run(factory(), data, days, log=log, **kw))
        log(f"{name:<14} {len(days)} days in {time.time() - t:.0f} s")
    new = pd.concat(results, ignore_index=True)
    path = RESULTS_DIR / "forecasts.parquet"
    if path.exists():
        old = pd.read_parquet(path)
        new = pd.concat([old[~old["model"].isin(names)], new], ignore_index=True)
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    new.to_parquet(path, index=False)
    return new


def load_results() -> pd.DataFrame:
    return pd.read_parquet(RESULTS_DIR / "forecasts.parquet")


def with_derived(res: pd.DataFrame) -> pd.DataFrame:
    """Add models built from stored forecasts, without refitting (all point-in-time):

    * ``ensemble``: mean of LEAR and LightGBM point forecasts;
    * ``lgbm_cqr``: LightGBM quantiles recalibrated by conformalized quantile regression;
    * ``lear_conformal``: LEAR + empirical quantiles of its recent errors.
    """
    from epf.backtest import probabilistic as pr

    have = set(res["model"])
    parts = [res]
    if {"lear", "lgbm"} <= have:
        w = res[res["model"].isin(["lear", "lgbm"])].pivot_table(
            index=["ts_utc", "day", "y"], columns="model", values="yhat"
        )
        ens = w.mean(axis=1).rename("yhat").reset_index().assign(model="ensemble")
        parts.append(ens.dropna(subset=["yhat"]))
    if "lgbm" in have:
        parts.append(pr.conformalize_quantiles(res, "lgbm"))
    if "lear" in have:
        parts.append(pr.conformal_from_point(res, "lear"))
    return pd.concat(parts, ignore_index=True)
