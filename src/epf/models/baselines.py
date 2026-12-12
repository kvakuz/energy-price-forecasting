"""Naive benchmarks used throughout the electricity price forecasting literature."""

from __future__ import annotations

import numpy as np
import pandas as pd

from epf.features.build import TARGET


class NaiveLag:
    """'Same local time, k days earlier'. k = 1 is the standard day-ahead benchmark."""

    def __init__(self, days: int):
        self.days = days
        self.name = f"naive_d{days}"

    def fit(self, train: pd.DataFrame) -> None:
        pass

    def predict(self, day: pd.DataFrame) -> np.ndarray:
        return day[f"{TARGET}_d{self.days}"].to_numpy()


class NaiveWeekly:
    """Weekly naive (Nowotarski & Weron): Monday, Saturday and Sunday copy the same day of
    last week, Tuesday-Friday copy yesterday."""

    name = "naive_weekly"

    def fit(self, train: pd.DataFrame) -> None:
        pass

    def predict(self, day: pd.DataFrame) -> np.ndarray:
        weekly = day["dow"].isin([0, 5, 6]).to_numpy()
        return np.where(weekly, day[f"{TARGET}_d7"], day[f"{TARGET}_d1"])
