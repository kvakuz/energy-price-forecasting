"""Gradient-boosted trees (LightGBM) for 15-minute day-ahead prices, point and quantiles.

One model per quantile level (pinball-loss objective) is trained on all point-in-time
features of ``epf.features.build``, with every quarter-hour as a row: unlike LEAR the model
sees the 15-minute structure of the market directly. The median (q = 0.5) is the point
forecast. Crossing quantiles are sorted, which never increases the pinball loss.

Hyper-parameters are fixed in advance (sensible defaults for ~50k rows), not tuned on the
test period, so the backtest stays an honest out-of-sample estimate.
"""

from __future__ import annotations

import lightgbm as lgb
import numpy as np
import pandas as pd

from epf.features.build import TARGET, feature_columns

LEVEL = "price_d1_mean"
QUANTILES = (0.05, 0.1, 0.25, 0.5, 0.75, 0.9, 0.95)
PARAMS = {
    "n_estimators": 500,
    "learning_rate": 0.05,
    "num_leaves": 31,
    "min_child_samples": 100,
    "subsample": 0.8,
    "subsample_freq": 1,
    "colsample_bytree": 0.8,
    "reg_lambda": 1.0,
    "n_jobs": 1,  # parallelism comes from the backtest engine (one process per chunk of days)
    "verbose": -1,
}


def qcol(q: float) -> str:
    return f"q{round(q * 100):02d}"


class LGBMQuantile:
    def __init__(self, quantiles=QUANTILES, name: str = "lgbm", relative: bool = False, **params):
        if 0.5 not in quantiles:
            raise ValueError("quantiles must include the median (0.5), used as point forecast")
        self.quantiles = tuple(sorted(quantiles))
        self.name = name
        self.relative = relative
        self.params = PARAMS | params

    def _level(self, df: pd.DataFrame) -> np.ndarray:
        """Trees cannot extrapolate beyond the training range, so with ``relative`` the model
        learns the deviation from yesterday's mean price and the level is added back."""
        return df[LEVEL].to_numpy() if self.relative else np.zeros(len(df))

    def fit(self, train: pd.DataFrame) -> None:
        self.features = feature_columns(train)
        X, y = train[self.features], train[TARGET] - self._level(train)
        self.models = {
            q: lgb.LGBMRegressor(objective="quantile", alpha=q, random_state=0, **self.params).fit(
                X, y
            )
            for q in self.quantiles
        }

    def predict(self, day: pd.DataFrame) -> pd.DataFrame:
        X = day[self.features]
        Q = np.column_stack([self.models[q].predict(X) for q in self.quantiles])
        Q.sort(axis=1)
        Q += self._level(day)[:, None]
        out = pd.DataFrame(Q, columns=[qcol(q) for q in self.quantiles])
        out.insert(0, "yhat", out[qcol(0.5)])
        return out
