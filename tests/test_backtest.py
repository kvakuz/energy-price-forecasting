import numpy as np
import pandas as pd
import pytest

from epf.backtest import engine, metrics
from epf.features.build import TARGET, build
from epf.models.baselines import NaiveLag, NaiveWeekly
from epf.models.lear import LEAR
from tests.test_features import synthetic


class Spy:
    """Records what the engine hands to the model."""

    name = "spy"

    def __init__(self):
        self.train_max_day = []
        self.saw_target = False

    def fit(self, train):
        self.train_max_day.append(train["day"].max())

    def predict(self, day):
        self.saw_target |= TARGET in day.columns
        self.day = day["day"].iloc[0]
        return np.zeros(len(day))


@pytest.fixture(scope="module")
def data():
    return build(*synthetic())


def test_engine_trains_only_on_the_past_and_hides_the_target(data):
    spy = Spy()
    days = pd.date_range("2025-10-20", "2025-10-25")
    engine.run(spy, data, days, window_days=10)
    assert all(m < d for m, d in zip(spy.train_max_day, days, strict=True))
    assert not spy.saw_target


def test_parallel_run_matches_sequential(data):
    days = pd.date_range("2025-10-20", "2025-10-29")
    a = engine.run(NaiveWeekly(), data, days)
    b = engine.run(NaiveWeekly(), data, days, n_jobs=2)
    pd.testing.assert_frame_equal(
        a.sort_values("ts_utc").reset_index(drop=True),
        b.sort_values("ts_utc").reset_index(drop=True),
    )


def test_lear_refuses_a_too_short_window(data):
    with pytest.raises(ValueError, match="more calibration days"):
        LEAR().fit(data[data["day"] < pd.Timestamp("2025-10-20")])


def test_naive_models(data):
    day = data[data["day"] == pd.Timestamp("2025-10-20")]  # a Monday
    assert np.allclose(NaiveLag(1).predict(day), day[f"{TARGET}_d1"])
    assert np.allclose(NaiveWeekly().predict(day), day[f"{TARGET}_d7"])  # Monday -> last week


def test_lear_beats_naive_on_a_learnable_signal():
    """Price driven by a weather variable: LEAR should find it, the naive model cannot."""
    price, actuals, weather = synthetic(start="2024-09-01")  # > 1 year: LEAR needs ~330 days
    wind = weather[weather["location"] == "slupsk"].set_index("ts_utc")["wind_speed_100m"]
    w = wind.reindex(price["ts_utc"].dt.floor("1h")).to_numpy()
    price["price_pln_mwh"] = 600 - 8 * w + np.random.default_rng(1).normal(0, 5, len(price))
    data = build(price, actuals, weather)
    days = pd.date_range("2025-11-06", "2025-11-08")
    res = pd.concat(
        [engine.run(LEAR(), data, days, window_days=364), engine.run(NaiveLag(1), data, days)]
    )
    s = metrics.summary(res, reference="naive_d1")
    assert s.loc["lear", "rMAE"] < 0.7


def test_metrics_basic():
    y, yhat = np.array([100.0, -50.0, 0.0]), np.array([110.0, -40.0, 0.0])
    assert metrics.mae(y, yhat) == pytest.approx(20 / 3)
    assert metrics.rmse(y, yhat) == pytest.approx(np.sqrt(200 / 3))
    assert metrics.smape(y, yhat) == pytest.approx(100 * np.mean([10 / 105, 10 / 45]))


def test_dm_test_direction_and_power():
    rng = np.random.default_rng(0)
    base = rng.gamma(2, 50, 300)
    better, worse = base, base + 10 + rng.normal(0, 5, 300)
    stat, p = metrics.dm_test(better, worse)
    assert stat < 0 and p < 0.001
    _, p_rev = metrics.dm_test(worse, better)
    assert p_rev > 0.999
    _, p_same = metrics.dm_test(base, base + rng.normal(0, 5, 300))
    assert 0.01 < p_same < 0.99


def test_summary_uses_common_periods_only():
    ts = pd.date_range("2025-01-01", periods=4, freq="1h", tz="UTC")
    day = pd.Timestamp("2025-01-01")
    a = pd.DataFrame({"ts_utc": ts, "day": day, "y": 10.0, "yhat": 12.0, "model": "a"})
    b = a.iloc[:2].assign(yhat=10.0, model="b")
    s = metrics.summary(pd.concat([a, b]), reference="a")
    assert s.attrs["n_periods"] == 2
    assert s.loc["b", "rMAE"] == 0
