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


def run_all(
    start: pd.Timestamp = TEST_START,
    end: pd.Timestamp | None = None,
    n_jobs: int | None = None,
    log: Callable[[str], None] = print,
) -> pd.DataFrame:
    data = feature_table()
    end = end or data["day"].max()
    days = pd.date_range(start, end, freq="D")
    n_jobs = n_jobs or max(1, (os.cpu_count() or 2) - 1)
    results = []
    for model, kw in [
        (NaiveLag(1), {}),
        (NaiveLag(7), {}),
        (NaiveWeekly(), {}),
        (LEAR(), {"window_days": LEAR_WINDOW_DAYS, "n_jobs": n_jobs}),
    ]:
        t = time.time()
        results.append(engine.run(model, data, days, log=log, **kw))
        log(f"{model.name:<14} {len(days)} days in {time.time() - t:.0f} s")
    out = pd.concat(results, ignore_index=True)
    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    out.to_parquet(RESULTS_DIR / "forecasts.parquet", index=False)
    return out


def load_results() -> pd.DataFrame:
    return pd.read_parquet(RESULTS_DIR / "forecasts.parquet")
