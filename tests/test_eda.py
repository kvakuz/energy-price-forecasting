import matplotlib

matplotlib.use("Agg")

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from epf import plots  # noqa: E402
from epf.analysis import eda  # noqa: E402


def frame(start, periods, freq, values, col="price_pln_mwh"):
    ts = pd.date_range(start, periods=periods, freq=freq, tz="UTC")
    return pd.DataFrame({"ts_utc": ts, col: values})


def test_period_hours_handles_the_15min_switch():
    hourly = frame("2025-09-30 20:00", 2, "1h", [1, 1])
    quarter = frame("2025-09-30 22:00", 4, "15min", [1, 1, 1, 1])
    df = pd.concat([hourly, quarter], ignore_index=True)
    assert eda.period_hours(df["ts_utc"]).tolist() == [1, 1, 0.25, 0.25, 0.25, 0.25]


def test_negative_hours_weights_quarter_hours():
    df = pd.concat(
        [
            frame("2025-06-01 10:00", 3, "1h", [-5, 10, -1], col="price_eur_mwh"),
            frame("2025-10-05 10:00", 4, "15min", [-1, -1, 3, 3], col="price_eur_mwh"),
        ],
        ignore_index=True,
    )
    neg = eda.negative_hours_by_year(df)
    assert neg.loc[neg["year"] == 2025, "negative_hours"].item() == 2.5


def test_daily_spread_uses_local_days():
    # 2025-01-01 23:30 UTC is already 2 Jan in Warsaw (UTC+1).
    df = frame("2025-01-01 22:00", 8, "15min", [10, 50, 30, 20, 100, 0, 0, 0])
    s = eda.daily_spread(df)
    jan1 = s.loc[s["day"] == "2025-01-01"].iloc[0]
    jan2 = s.loc[s["day"] == "2025-01-02"].iloc[0]
    assert (jan1["min"], jan1["max"], jan1["spread"]) == (10, 50, 40)
    assert (jan2["min"], jan2["max"]) == (0, 100)


def test_intraday_profile_spreads_hourly_prices_over_quarter_hours():
    df = frame("2025-06-01 22:00", 24, "1h", np.arange(24.0))  # local midnight = 22:00 UTC
    prof = eda.intraday_profile(df, months=(6,))
    assert prof.loc[0.0, 2025] == 0 and prof.loc[0.75, 2025] == 0  # 00:00-00:45 all hour 0
    assert prof.loc[13.25, 2025] == 13


def test_residual_load_and_binned_curve():
    n = 400
    rng = np.random.default_rng(0)
    demand = rng.uniform(10_000, 20_000, n)
    df = frame("2025-01-01", n, "15min", demand / 20)
    actuals = df[["ts_utc"]].assign(demand_mw=demand, wind_mw=1000.0, solar_mw=500.0)
    rl = eda.residual_load(df, actuals)
    assert np.allclose(rl["residual_mw"], demand - 1500)
    curve = eda.binned_curve(rl, "residual_mw", "price_pln_mwh", 2000, min_count=10)
    assert curve["median"].is_monotonic_increasing


def test_naive_mae_is_zero_for_a_repeating_day():
    df = frame("2025-01-01", 24 * 5, "1h", np.tile(np.arange(24.0), 5))
    assert eda.naive_mae(df, 24) == 0


def test_figures_render_on_synthetic_data():
    ts = pd.date_range("2025-04-01", "2025-09-30 23:45", freq="15min", tz="UTC")
    hour = ts.tz_convert(eda.TZ).hour
    price = 400 - 300 * np.exp(-((hour - 13) ** 2) / 8) + 400 * np.exp(-((hour - 20) ** 2) / 4)
    p = pd.DataFrame({"ts_utc": ts, "price_pln_mwh": price, "price_eur_mwh": price / 4.3})
    figs = [
        plots.price_history(eda.monthly_price_band(p)),
        plots.negative_hours(eda.negative_hours_by_year(p)),
        plots.duck_curve(eda.intraday_profile(p)),
        plots.price_heatmap(eda.hour_month_heatmap(p)),
        plots.spread(eda.monthly_spread(eda.daily_spread(p))),
    ]
    assert all(f.axes for f in figs)
    for f in figs:
        plots.plt.close(f)
