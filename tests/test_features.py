"""The most important test of the project: no information from after the gate closure."""

import numpy as np
import pandas as pd
import pytest

from epf.data.weather import LOCATIONS, VARIABLES
from epf.features.build import TARGET, build, feature_columns, gate_closure

# Spans the 15-min switch and the autumn DST change. END is local midnight (CET = UTC+1),
# so the last delivery day is complete.
START, END = "2025-09-01", "2025-11-09 23:00"


def synthetic(seed=0, start=START, end=END):
    rng = np.random.default_rng(seed)
    ts = pd.date_range(start, end, freq="15min", tz="UTC", inclusive="left")
    price = pd.DataFrame(
        {
            "ts_utc": ts,
            "price_pln_mwh": 400
            + 100 * np.sin(np.arange(len(ts)) / 15)
            + rng.normal(0, 20, len(ts)),
        }
    )
    actuals = pd.DataFrame(
        {
            "ts_utc": ts,
            "demand_mw": rng.uniform(12e3, 20e3, len(ts)),
            "wind_mw": rng.uniform(0, 6e3, len(ts)),
            "solar_mw": rng.uniform(0, 8e3, len(ts)),
        }
    )
    hours = pd.date_range(start, end, freq="1h", tz="UTC", inclusive="left")
    weather = pd.concat(
        [
            pd.DataFrame({"ts_utc": hours, "location": loc}).assign(
                **{v: rng.uniform(0, 50, len(hours)) for v in VARIABLES}
            )
            for loc in LOCATIONS
        ],
        ignore_index=True,
    )
    return price, actuals, weather


def test_gate_closure_is_noon_local_on_the_previous_day():
    assert gate_closure(pd.Timestamp("2025-01-15")) == pd.Timestamp("2025-01-14 11:00", tz="UTC")
    assert gate_closure(pd.Timestamp("2025-07-15")) == pd.Timestamp("2025-07-14 10:00", tz="UTC")


@pytest.mark.parametrize("day", ["2025-10-01", "2025-10-26", "2025-10-27", "2025-11-05"])
def test_no_lookahead_perturbation(day):
    """Scramble everything that was NOT known at the gate closure for ``day``.
    Not a single feature of that day may change."""
    day = pd.Timestamp(day)
    price, actuals, weather = synthetic()
    before = build(price, actuals, weather, dropna=False)

    gate = gate_closure(day)
    local_day = lambda ts: ts.dt.tz_convert("Europe/Warsaw").dt.tz_localize(None).dt.normalize()  # noqa: E731
    rng = np.random.default_rng(42)
    p2, a2, w2 = price.copy(), actuals.copy(), weather.copy()
    # Prices of day D and later are published after the gate closure.
    future_p = local_day(p2["ts_utc"]) >= day
    p2.loc[future_p, "price_pln_mwh"] = rng.normal(0, 1e4, future_p.sum())
    # Actuals of D-1 and later are not published yet at D-1 12:00.
    future_a = local_day(a2["ts_utc"]) >= day - pd.Timedelta(days=1)
    for c in ("demand_mw", "wind_mw", "solar_mw"):
        a2.loc[future_a, c] = rng.normal(0, 1e5, future_a.sum())
    # Weather forecasts for hours after day D are irrelevant for D.
    future_w = w2["ts_utc"] >= gate + pd.Timedelta(days=2)
    for v in VARIABLES:
        w2.loc[future_w, v] = rng.normal(0, 1e3, future_w.sum())
    after = build(p2, a2, w2, dropna=False)

    cols = feature_columns(before)
    x0 = before.loc[before["day"] == day, cols].reset_index(drop=True)
    x1 = after.loc[after["day"] == day, cols].reset_index(drop=True)
    assert len(x0) > 0
    pd.testing.assert_frame_equal(x0, x1)
    # Sanity check: the target itself did change, so the perturbation was real.
    assert not np.allclose(
        before.loc[before["day"] == day, TARGET], after.loc[after["day"] == day, TARGET]
    )


def test_dst_days_have_92_and_100_quarter_hours_and_no_duplicates():
    price, actuals, weather = synthetic()
    df = build(price, actuals, weather)
    sizes = df.groupby("day").size()
    assert sizes.loc[pd.Timestamp("2025-10-26")] == 100
    assert set(sizes.drop(pd.Timestamp("2025-10-26"))) == {96}
    assert not df["ts_utc"].duplicated().any()


def test_lag_features_point_to_the_right_day():
    price, actuals, weather = synthetic()
    df = build(price, actuals, weather)
    row = df[df["ts_utc"] == pd.Timestamp("2025-10-10 10:00", tz="UTC")].iloc[0]
    for k in (1, 7):
        src = price.loc[
            price["ts_utc"] == pd.Timestamp("2025-10-10 10:00", tz="UTC") - pd.Timedelta(days=k),
            "price_pln_mwh",
        ].item()
        assert row[f"{TARGET}_d{k}"] == pytest.approx(src)
