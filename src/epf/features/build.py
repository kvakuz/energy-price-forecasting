"""Point-in-time feature table for day-ahead price forecasting.

One row per 15-minute delivery period. Every feature for delivery day D is something that
was known before the day-ahead gate closure (D-1 12:00 local time):

* prices of day D-k for k >= 1: the D-1 auction result is published around 13:30 on D-2
  (measured from the PSE publication timestamps), before the gate closure for day D;
* PSE actuals (demand, wind, solar) of day D-k for k >= 2: they are first published
  ~21-27 h after the start of the delivery day, i.e. early on D-1 for day D-2;
* weather forecasts issued two days before each target hour (see epf.data.weather);
* the calendar.

``tests/test_features.py`` checks this with a perturbation test: changing any data from
after the gate closure must not change a single feature of day D.
"""

from __future__ import annotations

import holidays
import numpy as np
import pandas as pd

from epf.analysis.eda import WIND_LOCATIONS

TZ = "Europe/Warsaw"
PRICE_LAGS = (1, 2, 7)
ACTUAL_LAG = 2
TARGET = "price"


def gate_closure(day: pd.Timestamp) -> pd.Timestamp:
    """Day-ahead gate closure for delivery day ``day`` (local date): D-1 12:00 local, in UTC."""
    local = pd.Timestamp(day).tz_localize(None).normalize() - pd.Timedelta(hours=12)
    return local.tz_localize(TZ).tz_convert("UTC")


def _keys(ts_utc: pd.Series) -> pd.DataFrame:
    t = ts_utc.dt.tz_convert(TZ)
    return pd.DataFrame(
        {"day": t.dt.tz_localize(None).dt.normalize(), "slot": t.dt.hour * 60 + t.dt.minute}
    )


def _lagged(values: pd.DataFrame, cols: list[str], lag_days: int, suffix: str) -> pd.DataFrame:
    """Shift a (day, slot)-keyed table forward by ``lag_days``: row for day D gets D-lag values."""
    # On the autumn DST day local times 02:00-02:59 occur twice: average them so the
    # (day, slot) key is unique and the merge cannot duplicate rows.
    out = values.groupby(["day", "slot"], as_index=False)[cols].mean()
    out["day"] = out["day"] + pd.Timedelta(days=lag_days)
    return out.rename(columns={c: f"{c}{suffix}" for c in cols})


def _daily(values: pd.DataFrame, col: str, lag_days: int, prefix: str) -> pd.DataFrame:
    g = values.groupby("day")[col]
    out = pd.DataFrame(
        {f"{prefix}_mean": g.mean(), f"{prefix}_min": g.min(), f"{prefix}_max": g.max()}
    )
    out.index = out.index + pd.Timedelta(days=lag_days)
    return out.rename_axis("day").reset_index()


def weather_features(weather: pd.DataFrame) -> pd.DataFrame:
    """Hourly weather forecasts -> wide table keyed by ``hour_utc``."""
    wide = weather.pivot_table(
        index="ts_utc",
        columns="location",
        values=["wind_speed_100m", "shortwave_radiation", "temperature_2m", "cloud_cover"],
    )
    wide.columns = [f"wx_{var}_{loc}" for var, loc in wide.columns]
    ws = weather[weather["location"].isin(WIND_LOCATIONS)].groupby("ts_utc")["wind_speed_100m"]
    agg = pd.DataFrame(
        {
            "wx_wind": ws.mean(),
            "wx_wind_cubed": ws.apply(lambda s: (s**3).mean()),
            "wx_radiation": weather.groupby("ts_utc")["shortwave_radiation"].mean(),
            "wx_temperature": weather.groupby("ts_utc")["temperature_2m"].mean(),
            "wx_cloud": weather.groupby("ts_utc")["cloud_cover"].mean(),
        }
    )
    out = agg.join(wide).rename_axis("hour_utc").reset_index()
    return out


def build(
    price: pd.DataFrame, actuals: pd.DataFrame, weather: pd.DataFrame, *, dropna: bool = True
) -> pd.DataFrame:
    """Assemble the feature table. ``price`` must have ``ts_utc`` and ``price_pln_mwh``."""
    base = price[["ts_utc", "price_pln_mwh"]].rename(columns={"price_pln_mwh": TARGET})
    base = pd.concat([base.reset_index(drop=True), _keys(base["ts_utc"])], axis=1)

    # Calendar (local time).
    t = base["ts_utc"].dt.tz_convert(TZ)
    pl_holidays = holidays.Poland(years=range(t.dt.year.min(), t.dt.year.max() + 1))
    base["hour"] = t.dt.hour
    base["dow"] = t.dt.day_of_week
    base["is_holiday"] = base["day"].dt.date.map(lambda d: d in pl_holidays).astype(int)
    base["is_offday"] = ((base["dow"] >= 5) | (base["is_holiday"] == 1)).astype(int)
    doy = t.dt.day_of_year
    base["doy_sin"], base["doy_cos"] = (
        np.sin(2 * np.pi * doy / 365.25),
        np.cos(2 * np.pi * doy / 365.25),
    )

    # Price lags (same local time of day) and D-1 daily summary.
    p = base[["day", "slot", TARGET]]
    df = base
    for k in PRICE_LAGS:
        df = df.merge(_lagged(p, [TARGET], k, f"_d{k}"), on=["day", "slot"], how="left")
    df = df.merge(_daily(p, TARGET, 1, "price_d1"), on="day", how="left")

    # PSE actuals, lagged two days.
    a = pd.concat([actuals.reset_index(drop=True), _keys(actuals["ts_utc"])], axis=1)
    a["residual_mw"] = a["demand_mw"] - a["wind_mw"] - a["solar_mw"]
    cols = ["demand_mw", "wind_mw", "solar_mw", "residual_mw"]
    sfx = f"_d{ACTUAL_LAG}"
    df = df.merge(_lagged(a, cols, ACTUAL_LAG, sfx), on=["day", "slot"], how="left")
    df = df.merge(_daily(a, "residual_mw", ACTUAL_LAG, f"residual{sfx}"), on="day", how="left")

    # Weather forecasts for the target hour, plus daily means for day D.
    wx = weather_features(weather)
    df["hour_utc"] = df["ts_utc"].dt.floor("1h")
    df = df.merge(wx, on="hour_utc", how="left")
    for c in ("wx_wind", "wx_radiation", "wx_temperature"):
        df[f"{c}_daymean"] = df.groupby("day")[c].transform("mean")
    df = df.drop(columns="hour_utc").sort_values("ts_utc").reset_index(drop=True)

    # The spring DST day has no 02:00-02:59 local, so the lagged values of the days that look
    # back at it are missing for those slots. Fill them from the neighbouring quarter-hours of
    # the same lagged day (still information from before the gate closure).
    lag_cols = [f"{TARGET}_d{k}" for k in PRICE_LAGS] + [f"{c}{sfx}" for c in cols]
    df[lag_cols] = df.groupby("day")[lag_cols].transform(lambda s: s.ffill(limit=4).bfill(limit=4))

    if dropna:
        need = [c for c in df.columns if c.startswith(("price_d", "wx_wind", "wx_rad"))]
        need += [f"{TARGET}_d{k}" for k in PRICE_LAGS] + [f"residual_mw{sfx}"]
        complete = df.groupby("day")[need].transform(lambda s: s.notna().all()).all(axis=1)
        df = df[complete].reset_index(drop=True)
    return df


def feature_columns(df: pd.DataFrame) -> list[str]:
    return [c for c in df.columns if c not in ("ts_utc", "day", TARGET)]
