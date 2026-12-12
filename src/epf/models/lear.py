"""LEAR: LASSO-estimated autoregressive model (Uniejewski, Nowotarski & Weron 2016;
Lago, Marcjasz, De Schutter & Weron 2021), the standard open benchmark for day-ahead prices.

One linear model per local hour of the day, fitted on a rolling calibration window:

* inputs: hourly prices of D-1, D-2, D-3 and D-7 (all 24 hours), exogenous forecasts for
  D, D-1 and D-7 (here: point-in-time wind, radiation and temperature forecasts), and
  day-of-week dummies;
* prices are variance-stabilised with the asinh transform after median/MAD scaling;
* the LASSO penalty is chosen per hour by AIC (``LassoLarsIC``).

The market has 15-minute products since Oct 2025; LEAR forecasts hourly prices and every
quarter-hour gets the forecast of its hour. The ML models of the next stage model quarters.
"""

from __future__ import annotations

import warnings

import numpy as np
import pandas as pd
from sklearn.exceptions import ConvergenceWarning
from sklearn.linear_model import LassoLarsIC

from epf.features.build import TARGET

EXOG = ("wx_wind", "wx_radiation", "wx_temperature")
PRICE_LAGS = (1, 2, 3, 7)
EXOG_LAGS = (0, 1, 7)


def _hourly(df: pd.DataFrame, col: str) -> pd.DataFrame:
    """days x 24 matrix of hourly means (gaps from the spring DST day filled from neighbours)."""
    m = df.pivot_table(index="day", columns="hour", values=col, aggfunc="mean")
    return m.reindex(columns=range(24)).ffill(axis=1).bfill(axis=1)


class LEAR:
    def __init__(self, name: str = "lear"):
        self.name = name

    # -- design matrix -------------------------------------------------------------
    def _design(self, prices: pd.DataFrame, exog: dict[str, pd.DataFrame], days) -> np.ndarray:
        blocks = []
        for k in PRICE_LAGS:
            blocks.append(prices.reindex(days - pd.Timedelta(days=k)).to_numpy())
        for x in exog.values():
            for k in EXOG_LAGS:
                blocks.append(x.reindex(days - pd.Timedelta(days=k)).to_numpy())
        dow = np.zeros((len(days), 7))
        dow[np.arange(len(days)), days.day_of_week] = 1
        blocks.append(dow)
        return np.hstack(blocks)

    def _scale_price(self, p: pd.DataFrame) -> pd.DataFrame:
        return np.arcsinh((p - self.med) / self.mad)

    # -- model protocol ------------------------------------------------------------
    def fit(self, train: pd.DataFrame) -> None:
        prices = _hourly(train, TARGET)
        self.med = float(np.nanmedian(prices.to_numpy()))
        self.mad = float(np.nanmedian(np.abs(prices.to_numpy() - self.med))) or 1.0
        self.prices = self._scale_price(prices)
        raw_exog = {c: _hourly(train, c) for c in EXOG}
        self.ex_mu = {c: np.nanmean(x.to_numpy()) for c, x in raw_exog.items()}
        self.ex_sd = {c: np.nanstd(x.to_numpy()) or 1.0 for c, x in raw_exog.items()}
        self.exog = {c: (x - self.ex_mu[c]) / self.ex_sd[c] for c, x in raw_exog.items()}

        days = self.prices.index
        X = self._design(self.prices, self.exog, days)
        ok = ~np.isnan(X).any(axis=1)
        X, Y = X[ok], self.prices.to_numpy()[ok]
        if len(X) <= X.shape[1] + 1:
            raise ValueError(
                f"LEAR needs more calibration days than inputs: got {len(X)} days for "
                f"{X.shape[1]} inputs; use a window of at least ~{X.shape[1] + 10} days."
            )
        self.models = []
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", ConvergenceWarning)
            for h in range(24):
                m = LassoLarsIC(criterion="aic", max_iter=2500)
                m.fit(X, Y[:, h])
                self.models.append(m)

    def predict(self, day: pd.DataFrame) -> np.ndarray:
        d = day["day"].iloc[0]
        exog = {}
        for c in EXOG:
            today = (_hourly(day, c) - self.ex_mu[c]) / self.ex_sd[c]
            exog[c] = pd.concat([self.exog[c], today])
        X = self._design(self.prices, exog, pd.DatetimeIndex([d]))
        X = np.nan_to_num(X)  # a missing lag (rare data gap) contributes nothing
        hourly = np.array([m.predict(X)[0] for m in self.models])
        hourly = np.sinh(hourly) * self.mad + self.med
        return hourly[day["hour"].to_numpy()]
