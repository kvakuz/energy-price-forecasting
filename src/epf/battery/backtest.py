"""What is a forecast worth? Battery arbitrage backtest in PLN.

For every test day each strategy commits a 15-minute charge/discharge schedule using only
its forecast for that day, and is paid the actual day-ahead prices. Strategies:

* ``perfect``: schedule on the actual prices, the unreachable upper bound;
* ``point:<model>``: schedule on a point forecast (naive, LEAR, LightGBM, ensemble);
* ``stoch:lam=<x>``: schedule on 56 joint price scenarios built from the calibrated
  LightGBM quantiles (``epf.battery.scenarios``), maximising
  (1 - lam) E[profit] + lam CVaR_10%[profit]. lam = 0 is risk neutral.

``uv run epf battery`` -> data/results/battery.parquet
"""

from __future__ import annotations

from collections.abc import Callable

import numpy as np
import pandas as pd

from epf.backtest import runner
from epf.battery import scenarios as sc
from epf.battery.lp import Battery, optimise, profit

POINT_MODELS = ("naive_d1", "lear", "lgbm", "ensemble")
SCENARIO_MODEL = "lgbm_cqr"
LAMBDAS = (0.0, 0.3, 0.6, 0.9)
CVAR_ALPHA = 0.1
N_SCENARIOS = 56
MIN_PAST_DAYS = 28
DT = 0.25
DEFAULT_BATTERY = Battery()  # 1 MW / 2 MWh, see epf.battery.lp


def run(
    forecasts: pd.DataFrame | None = None,
    battery: Battery = DEFAULT_BATTERY,
    lambdas=LAMBDAS,
    log: Callable[[str], None] | None = print,
) -> pd.DataFrame:
    """One row per (day, strategy): profit_pln, discharged_mwh."""
    res = runner.with_derived(runner.load_results() if forecasts is None else forecasts)
    prob = res[res["model"] == SCENARIO_MODEL]
    pits = sc.pit_table(prob)
    by_model = {m: dict(tuple(g.groupby("day"))) for m, g in res.groupby("model")}
    days = sorted(by_model[SCENARIO_MODEL])
    rows = []
    for i, d in enumerate(days):
        if (pits.index < d).sum() < MIN_PAST_DAYS or any(
            d not in by_model[m] for m in POINT_MODELS
        ):
            continue
        actual = by_model[SCENARIO_MODEL][d].sort_values("ts_utc")
        y = actual["y"].to_numpy()

        def add(name: str, sched, y=y, d=d) -> None:
            rows.append(
                {
                    "day": d,
                    "strategy": name,
                    "profit_pln": profit(sched, y, battery, DT),
                    "discharged_mwh": sched.discharge.sum() * DT,
                }
            )

        add("perfect", optimise(y, battery, DT))
        for m in POINT_MODELS:
            f = by_model[m][d].sort_values("ts_utc")
            add(f"point:{m}", optimise(f["yhat"].to_numpy(), battery, DT))
        S = sc.scenarios(actual, pits, n=N_SCENARIOS)
        for lam in lambdas:
            add(f"stoch:lam={lam:g}", optimise(S, battery, DT, lam=lam, alpha=CVAR_ALPHA))
        if log and (i + 1) % 100 == 0:
            log(f"battery: {i + 1}/{len(days)} days")
    out = pd.DataFrame(rows)
    runner.RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    if forecasts is None:
        out.to_parquet(runner.RESULTS_DIR / "battery.parquet", index=False)
    return out


def load() -> pd.DataFrame:
    return pd.read_parquet(runner.RESULTS_DIR / "battery.parquet")


def summary(results: pd.DataFrame, battery: Battery = DEFAULT_BATTERY) -> pd.DataFrame:
    """Profit per strategy: total, per MW per year, share of perfect foresight, risk."""
    p = results.pivot_table(index="day", columns="strategy", values="profit_pln")
    cyc = results.pivot_table(index="day", columns="strategy", values="discharged_mwh")
    out = pd.DataFrame(
        {
            "total PLN": p.sum(),
            "PLN / MW / year": p.mean() * 365 / battery.power_mw,
            "% of perfect": 100 * p.sum() / p["perfect"].sum(),
            "worst day PLN": p.min(),
            "5% day PLN": p.quantile(0.05),
            "loss days": (p < 0).sum(),
            "cycles / day": cyc.mean() / battery.energy_mwh,
        }
    ).sort_values("total PLN", ascending=False)
    out.attrs["n_days"] = len(p)
    return out


def block_bootstrap_diff(
    a: np.ndarray, b: np.ndarray, block: int = 7, n_boot: int = 5000, seed: int = 0
) -> tuple[float, float, float, float]:
    """Moving-block bootstrap of the mean daily profit difference a - b (keeps the weekly
    dependence of daily profits). Returns (mean, 2.5%, 97.5%, share of resamples <= 0)."""
    d = np.asarray(a, float) - np.asarray(b, float)
    n = len(d)
    rng = np.random.default_rng(seed)
    n_blocks = int(np.ceil(n / block))
    starts = rng.integers(0, n - block + 1, size=(n_boot, n_blocks))
    idx = (starts[:, :, None] + np.arange(block)[None, None, :]).reshape(n_boot, -1)[:, :n]
    means = d[idx].mean(axis=1)
    lo, hi = np.quantile(means, [0.025, 0.975])
    return float(d.mean()), float(lo), float(hi), float((means <= 0).mean())


def compare(results: pd.DataFrame, pairs, per_year: bool = True) -> pd.DataFrame:
    """Bootstrap confidence intervals of profit differences, in PLN per MW per year."""
    p = results.pivot_table(index="day", columns="strategy", values="profit_pln").sort_index()
    k = 365 if per_year else 1
    rows = []
    for a, b in pairs:
        mean, lo, hi, p_le0 = block_bootstrap_diff(p[a].to_numpy(), p[b].to_numpy())
        rows.append(
            {
                "A": a,
                "B": b,
                "A - B": k * mean,
                "CI 2.5%": k * lo,
                "CI 97.5%": k * hi,
                "P(A <= B)": p_le0,
            }
        )
    return pd.DataFrame(rows)
