import numpy as np
import pandas as pd
import pytest

from epf import live
from epf.features.build import gate_closure
from epf.models.gbm import QUANTILES, qcol
from tests.test_features import synthetic


def test_tomorrow_and_day_periods():
    now = pd.Timestamp("2026-03-28 09:00", tz="Europe/Warsaw")
    assert live.tomorrow(now) == pd.Timestamp("2026-03-29")
    assert len(live.day_periods(pd.Timestamp("2026-03-29"))) == 92  # spring DST
    assert len(live.day_periods(pd.Timestamp("2026-10-25"))) == 100  # autumn DST
    assert len(live.day_periods(pd.Timestamp("2026-12-13"))) == 96


def test_as_of_keeps_only_what_was_public_at_the_gate():
    price, actuals, weather = synthetic()
    day = pd.Timestamp("2025-10-20")
    p, a, w = live.as_of(price, actuals, weather, day)
    local = lambda s: s.dt.tz_convert("Europe/Warsaw").dt.tz_localize(None).dt.normalize()  # noqa: E731
    known = p.dropna()
    assert local(known["ts_utc"]).max() == day - pd.Timedelta(days=1)
    assert p["price_pln_mwh"].isna().sum() == 96  # placeholder rows of day D
    assert local(a["ts_utc"]).max() == day - pd.Timedelta(days=2)
    assert w["ts_utc"].max() < live.day_periods(day + pd.Timedelta(days=1))[0]
    assert gate_closure(day) < live.day_periods(day)[0]


def test_forecast_end_to_end_on_synthetic_data(tmp_path):
    price, actuals, weather = synthetic(start="2025-06-01")
    day = pd.Timestamp("2025-11-05")
    f = live.forecast(
        day, (price, actuals, weather), log=lambda _: None, model_params={"n_estimators": 20}
    )
    assert len(f) == 96
    Q = f[[qcol(q) for q in QUANTILES]].to_numpy()
    assert (np.diff(Q, axis=1) >= 0).all()
    # battery schedules respect the physics
    for prefix in ("battery", "naive_battery"):
        assert f[f"{prefix}_soc_mwh"].between(-1e-6, live.BATTERY.energy_mwh + 1e-6).all()
    # the naive benchmark is yesterday's price at the same time
    yesterday = price.set_index("ts_utc")["price_pln_mwh"]
    assert np.allclose(f["naive_d1"], yesterday.reindex(f["ts_utc"] - pd.Timedelta(days=1)))

    # round trip through the stored file, then scoring and the report
    live.save_forecast(f, tmp_path)
    record = live.update_track_record(price, tmp_path)
    assert list(record["day"]) == ["2025-11-05"]
    row = record.iloc[0]
    assert row["profit_perfect"] >= row["profit_battery"] - 1e-6
    assert row["profit_perfect"] >= row["profit_naive_battery"] - 1e-6
    assert 0 <= row["cover_90"] <= 1
    # scoring twice does not duplicate the day
    assert len(live.update_track_record(price, tmp_path)) == 1
    readme = live.write_report(record, f, tmp_path).read_text()
    assert "Track record: 1 day" in readme
    assert (tmp_path / "tomorrow.png").exists() and (tmp_path / "track_record.png").exists()


def test_unpublished_prices_are_not_scored(tmp_path):
    price, actuals, weather = synthetic(start="2025-06-01")
    day = pd.Timestamp("2025-11-05")
    f = live.forecast(
        day, (price, actuals, weather), log=lambda _: None, model_params={"n_estimators": 20}
    )
    live.save_forecast(f, tmp_path)
    before = price[price["ts_utc"] < live.day_periods(day)[0]]
    assert len(live.update_track_record(before, tmp_path)) == 0


def test_incomplete_inputs_raise():
    price, actuals, weather = synthetic(start="2025-06-01")
    day = pd.Timestamp("2025-11-05")
    w = weather[weather["ts_utc"] < live.day_periods(day)[0]]  # no weather forecast for D
    with pytest.raises(RuntimeError, match="incomplete"):
        live.forecast(day, (price, actuals, w), log=lambda _: None)
