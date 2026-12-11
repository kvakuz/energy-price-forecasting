"""Exploratory analysis: pure functions from raw frames to small summary tables.

Conventions: inputs use ``ts_utc`` (period start, UTC). Anything about the time of day,
the calendar day or the season is computed in local market time (Europe/Warsaw).
Prices change from hourly to 15-minute periods on 2025-10-01, so statistics that count
periods weight them by their duration in hours.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

TZ = "Europe/Warsaw"
WIND_LOCATIONS = ("slupsk", "koszalin", "suwalki")
SEASONS = {12: "Winter", 1: "Winter", 2: "Winter", 6: "Summer", 7: "Summer", 8: "Summer"}


def local(ts: pd.Series) -> pd.Series:
    return ts.dt.tz_convert(TZ)


def period_hours(ts: pd.Series) -> pd.Series:
    """Duration of each period in hours (1 before the 15-minute switch, 0.25 after)."""
    nxt = ts.shift(-1) - ts
    nxt = nxt.where(nxt <= pd.Timedelta("1h"))  # gaps: fall back to the previous step
    return (nxt.ffill().fillna(pd.Timedelta("1h")) / pd.Timedelta("1h")).astype(float)


def to_hourly(df: pd.DataFrame, cols: list[str]) -> pd.DataFrame:
    """Average mixed-resolution data to hourly means (UTC)."""
    out = df.set_index("ts_utc")[cols].resample("1h").mean().dropna(how="all")
    return out.reset_index()


def monthly_price_band(prices: pd.DataFrame, col: str = "price_eur_mwh") -> pd.DataFrame:
    """Monthly mean of hourly prices with the 10th-90th percentile band."""
    h = to_hourly(prices, [col]).set_index("ts_utc")[col]
    g = h.groupby(h.index.tz_convert(TZ).tz_localize(None).to_period("M"))
    out = pd.DataFrame({"mean": g.mean(), "p10": g.quantile(0.1), "p90": g.quantile(0.9)})
    out.index = out.index.to_timestamp()
    out.index.name = "month"
    return out.reset_index()


def negative_hours_by_year(prices: pd.DataFrame, col: str = "price_eur_mwh") -> pd.DataFrame:
    """Hours per year with a negative day-ahead price (15-minute periods count as 0.25 h)."""
    df = prices.sort_values("ts_utc").reset_index(drop=True)
    hours = period_hours(df["ts_utc"]).where(df[col] < 0, 0.0)
    year = local(df["ts_utc"]).dt.year
    return hours.groupby(year).sum().rename("negative_hours").rename_axis("year").reset_index()


def intraday_profile(
    prices: pd.DataFrame, col: str = "price_pln_mwh", months: tuple[int, ...] = (4, 5, 6, 7, 8, 9)
) -> pd.DataFrame:
    """Mean price by local time of day (15-min slots), one column per year, for given months.

    Hourly prices (before Oct 2025) are spread over their four quarter-hours.
    """
    q = prices.set_index("ts_utc")[[col]].resample("15min").ffill(limit=3).dropna()
    t = q.index.tz_convert(TZ)
    q = q[t.month.isin(months)]
    t = q.index.tz_convert(TZ)
    q = q.assign(year=t.year, slot=t.hour + t.minute / 60)
    return q.pivot_table(index="slot", columns="year", values=col, aggfunc="mean")


def hour_month_heatmap(prices: pd.DataFrame, col: str = "price_pln_mwh") -> pd.DataFrame:
    """Mean price by local hour of day (rows) and calendar month (columns)."""
    h = to_hourly(prices, [col])
    t = local(h["ts_utc"])
    return h.assign(hour=t.dt.hour, month=t.dt.month).pivot_table(
        index="hour", columns="month", values=col, aggfunc="mean"
    )


def daily_spread(prices: pd.DataFrame, col: str = "price_pln_mwh") -> pd.DataFrame:
    """Max minus min price per local delivery day: the raw arbitrage opportunity."""
    day = local(prices["ts_utc"]).dt.date
    g = prices.groupby(day)[col]
    out = pd.DataFrame({"max": g.max(), "min": g.min()})
    out["spread"] = out["max"] - out["min"]
    out.index = pd.to_datetime(out.index)
    out.index.name = "day"
    return out.reset_index()


def monthly_spread(spread: pd.DataFrame) -> pd.DataFrame:
    g = spread.groupby(spread["day"].dt.to_period("M"))["spread"]
    out = pd.DataFrame({"median": g.median(), "p25": g.quantile(0.25), "p75": g.quantile(0.75)})
    out.index = out.index.to_timestamp()
    out.index.name = "month"
    out = out.reset_index()
    out.attrs["last_day"] = f"{spread['day'].max():%-d %b %Y}"
    return out


def residual_load(prices: pd.DataFrame, actuals: pd.DataFrame) -> pd.DataFrame:
    """Join prices with residual load = demand - wind - solar (all MW, same periods)."""
    df = prices.merge(actuals[["ts_utc", "demand_mw", "wind_mw", "solar_mw"]], on="ts_utc")
    df["residual_mw"] = df["demand_mw"] - df["wind_mw"] - df["solar_mw"]
    return df.dropna(subset=["residual_mw"]).reset_index(drop=True)


def binned_curve(
    df: pd.DataFrame, x: str, y: str, width: float, min_count: int = 50
) -> pd.DataFrame:
    """Median and interquartile range of ``y`` in bins of ``x`` (bins with few points dropped)."""
    edges = np.arange(np.floor(df[x].min() / width) * width, df[x].max() + width, width)
    b = pd.cut(df[x], edges)
    g = df.groupby(b, observed=True)[y]
    out = pd.DataFrame(
        {
            "x": [iv.mid for iv in g.median().index],
            "median": g.median().to_numpy(),
            "p25": g.quantile(0.25).to_numpy(),
            "p75": g.quantile(0.75).to_numpy(),
            "count": g.size().to_numpy(),
        }
    )
    return out[out["count"] >= min_count].reset_index(drop=True)


def forecast_skill(actuals: pd.DataFrame, weather: pd.DataFrame) -> pd.DataFrame:
    """Hourly actual wind/solar generation next to the point-in-time weather forecasts.

    Wind speed is averaged over the northern wind-farm locations, radiation and
    temperature over all locations.
    """
    a = to_hourly(actuals, ["wind_mw", "solar_mw", "demand_mw"]).set_index("ts_utc")
    w = weather.groupby("ts_utc").agg(
        radiation=("shortwave_radiation", "mean"), temperature=("temperature_2m", "mean")
    )
    ws = weather[weather["location"].isin(WIND_LOCATIONS)].groupby("ts_utc")["wind_speed_100m"]
    w["wind_speed"] = ws.mean()
    return a.join(w, how="inner").dropna().reset_index()


def autocorrelation(prices: pd.DataFrame, lags_h: list[int], col: str = "price_pln_mwh") -> dict:
    h = to_hourly(prices, [col]).set_index("ts_utc")[col].asfreq("1h")
    return {lag: float(h.autocorr(lag)) for lag in lags_h}


def naive_mae(prices: pd.DataFrame, lag_h: int, col: str = "price_pln_mwh") -> float:
    """MAE of 'same hour, lag_h hours earlier' on hourly prices.

    Valid as a day-ahead forecast for lag_h >= 24: the D-1 prices are published on D-2,
    before the gate closure for day D.
    """
    h = to_hourly(prices, [col]).set_index("ts_utc")[col].asfreq("1h")
    return float((h - h.shift(lag_h)).abs().mean())
