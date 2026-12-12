import numpy as np
import pandas as pd
import pytest

from epf.backtest import engine
from epf.backtest.probabilistic import (
    conformal_from_point,
    conformalize_quantiles,
    pinball,
    prob_summary,
)
from epf.features.build import build
from epf.models.gbm import QUANTILES, LGBMQuantile, qcol
from tests.test_features import synthetic


def fake_results(n_days=90, seed=0, spread=1.0):
    """Price = forecast + N(0, 50) noise; the model's quantiles are too narrow by ``spread``."""
    rng = np.random.default_rng(seed)
    ts = pd.date_range("2025-01-01", periods=n_days * 24, freq="1h", tz="UTC")
    yhat = 400 + 100 * np.sin(np.arange(len(ts)) / 4)
    y = yhat + rng.normal(0, 50, len(ts))
    r = pd.DataFrame({"ts_utc": ts, "y": y, "yhat": yhat, "model": "m"})
    r["day"] = ts.tz_convert("Europe/Warsaw").tz_localize(None).normalize()
    from scipy.stats import norm

    for q in QUANTILES:
        r[qcol(q)] = yhat + spread * 50 * norm.ppf(q)
    return r


def test_pinball_known_values():
    # q = 0.9, y above the forecast by 10 -> 9; below by 10 -> 1
    assert pinball(np.array([10.0]), np.array([[0.0]]), [0.9])[0] == pytest.approx(9)
    assert pinball(np.array([-10.0]), np.array([[0.0]]), [0.9])[0] == pytest.approx(1)


def test_well_calibrated_quantiles_have_nominal_coverage():
    s = prob_summary(fake_results(spread=1.0))
    assert s.loc["m", "cover 90%"] == pytest.approx(90, abs=2)
    assert s.loc["m", "cover 50%"] == pytest.approx(50, abs=3)


def test_cqr_repairs_too_narrow_intervals():
    r = fake_results(spread=0.4)  # intervals far too narrow
    before = prob_summary(r)
    after = prob_summary(conformalize_quantiles(r, "m"))
    assert before.loc["m", "cover 90%"] < 60
    assert after.loc["m_cqr", "cover 90%"] == pytest.approx(90, abs=3)
    assert after.loc["m_cqr", "pinball"] < before.loc["m", "pinball"]


def test_conformal_from_point_coverage_and_no_lookahead():
    r = fake_results()
    c = conformal_from_point(r, "m")
    s = prob_summary(c)
    assert s.loc["m_conformal", "cover 80%"] == pytest.approx(80, abs=4)
    # Scrambling the outcome of day D must not change the quantiles of day D.
    d = c["day"].iloc[-1]
    r2 = r.copy()
    r2.loc[r2["day"] == d, "y"] = 1e6
    c2 = conformal_from_point(r2, "m")
    cols = [qcol(q) for q in QUANTILES]
    pd.testing.assert_frame_equal(
        c.loc[c["day"] == d, cols].reset_index(drop=True),
        c2.loc[c2["day"] == d, cols].reset_index(drop=True),
    )


def test_lgbm_quantiles_are_ordered_and_median_is_point():
    data = build(*synthetic())
    days = pd.date_range("2025-11-05", "2025-11-06")
    r = engine.run(LGBMQuantile(n_estimators=30), data, days, refit_every=7)
    Q = r[[qcol(q) for q in QUANTILES]].to_numpy()
    assert (np.diff(Q, axis=1) >= 0).all()
    assert np.allclose(r["yhat"], r[qcol(0.5)])


def test_refit_schedule_does_not_depend_on_chunking():
    data = build(*synthetic())
    days = pd.date_range("2025-10-28", "2025-11-08")
    m = lambda: LGBMQuantile(quantiles=(0.5,), n_estimators=20)  # noqa: E731
    a = engine.run(m(), data, days, refit_every=7)
    b = engine.run(m(), data, days, refit_every=7, n_jobs=3)
    pd.testing.assert_frame_equal(
        a.sort_values("ts_utc").reset_index(drop=True),
        b.sort_values("ts_utc").reset_index(drop=True),
    )
