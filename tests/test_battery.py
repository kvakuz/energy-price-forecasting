import numpy as np
import pandas as pd
import pytest

from epf.battery import scenarios as sc
from epf.battery.backtest import block_bootstrap_diff
from epf.battery.lp import Battery, optimise, profit
from epf.models.gbm import QUANTILES, qcol

B = Battery()
STEP = np.r_[np.full(24, 300.0), np.full(24, 100.0), np.full(24, 200.0), np.full(24, 900.0)]


def test_lp_hand_solution():
    # Sell the initial 1 MWh at 300, fill up (2 MWh) at 100, sell 2 MWh at 900 and end at the
    # required 1 MWh: 0.94 MWh sold at 300 and 0.94 at 900; wear 40 PLN per MWh discharged.
    s = optimise(STEP, B)
    expected = 0.94 * 300 + 0.94 * 900 - 100 * 2 / 0.94 - 40 * 2 * 0.94
    assert profit(s, STEP, B) == pytest.approx(expected, rel=1e-6)


def test_lp_respects_physics():
    rng = np.random.default_rng(0)
    p = rng.normal(400, 300, 96)
    s = optimise(p, B)
    assert (s.charge >= -1e-9).all() and (s.charge <= B.power_mw + 1e-9).all()
    assert (s.soc >= -1e-9).all() and (s.soc <= B.energy_mwh + 1e-9).all()
    soc = B.energy_mwh * B.soc0 + np.cumsum(
        B.eta_charge * s.charge * 0.25 - s.discharge * 0.25 / B.eta_discharge
    )
    assert np.allclose(soc, s.soc, atol=1e-6)
    assert s.soc[-1] == pytest.approx(B.energy_mwh * B.soc0, abs=1e-6)


def test_flat_prices_mean_no_trading():
    s = optimise(np.full(96, 500.0), B)
    assert profit(s, np.full(96, 500.0), B) == pytest.approx(0, abs=1e-6)


def test_risk_neutral_stochastic_equals_deterministic_on_mean():
    rng = np.random.default_rng(1)
    S = STEP[:, None] + rng.normal(0, 150, (96, 30))
    a, b = optimise(S, B, lam=0.0), optimise(S.mean(axis=1), B)
    m = S.mean(axis=1)
    assert profit(a, m, B) == pytest.approx(profit(b, m, B), rel=1e-6)


def test_more_risk_aversion_never_raises_expected_profit():
    rng = np.random.default_rng(2)
    S = STEP[:, None] + rng.normal(0, 300, (96, 40))
    exp = [
        np.mean([profit(optimise(S, B, lam=lam), S[:, k], B) for k in range(40)])
        for lam in (0.0, 0.5, 0.95)
    ]
    assert exp[0] >= exp[1] - 1e-6 >= exp[2] - 2e-6


def test_inverse_cdf_and_pit_roundtrip():
    Q = np.sort(np.random.default_rng(3).normal(400, 100, (10, len(QUANTILES))), axis=1)
    u = np.tile(np.linspace(0.02, 0.98, 7), (10, 1))
    x = sc.inverse_cdf(Q, u)
    back = np.vstack([sc.pit(Q, x[:, k]) for k in range(u.shape[1])]).T
    assert np.allclose(back, u, atol=1e-9)
    # the forecast quantile levels map back to the forecast quantiles
    assert np.allclose(sc.inverse_cdf(Q, np.tile(QUANTILES, (10, 1))), Q)


def _forecasts(n_days=40, seed=0):
    rng = np.random.default_rng(seed)
    ts = pd.date_range("2025-03-01", periods=n_days * 96, freq="15min", tz="UTC")
    mu = 400 + 150 * np.sin(np.arange(len(ts)) / 15)
    from scipy.stats import norm

    f = pd.DataFrame({"ts_utc": ts, "y": mu + rng.normal(0, 60, len(ts)), "yhat": mu})
    f["day"] = ts.tz_convert("Europe/Warsaw").tz_localize(None).normalize()
    for q in QUANTILES:
        f[qcol(q)] = mu + 60 * norm.ppf(q)
    return f


def test_scenarios_use_only_past_days():
    f = _forecasts()
    d = f["day"].iloc[-1]
    day = f[f["day"] == d]
    s1 = sc.scenarios(day, sc.pit_table(f), n=20)
    f2 = f.copy()
    f2.loc[f2["day"] == d, "y"] = 1e6  # the outcome of day D itself
    s2 = sc.scenarios(day, sc.pit_table(f2), n=20)
    assert s1.shape == (len(day), 20)
    assert np.allclose(s1, s2)


def test_scenarios_are_calibrated_when_forecasts_are():
    f = _forecasts(n_days=80)
    d = f["day"].iloc[-1]
    S = sc.scenarios(f[f["day"] == d], sc.pit_table(f), n=60)
    Q = f.loc[f["day"] == d, [qcol(0.1), qcol(0.9)]].to_numpy()
    inside = ((Q[:, :1] <= S) & (Q[:, 1:] >= S)).mean()
    assert inside == pytest.approx(0.8, abs=0.08)


def test_block_bootstrap_interval():
    rng = np.random.default_rng(4)
    a = rng.normal(100, 50, 400)
    mean, lo, hi, p = block_bootstrap_diff(a, np.zeros(400))
    assert lo < 100 < hi and lo < mean < hi and p < 0.001
