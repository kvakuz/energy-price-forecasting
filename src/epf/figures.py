"""Regenerate all figures into report/figures: ``uv run python -m epf.figures``."""

from __future__ import annotations

import pandas as pd

from epf import plots
from epf.analysis import eda
from epf.data import store

LONG_HISTORY_START = pd.Timestamp("2018-01-01", tz="UTC")  # Energy-Charts has gaps before


def load_inputs() -> dict[str, pd.DataFrame]:
    ec = store.load("energy_charts_price")
    return {
        "ec": ec[ec["ts_utc"] >= LONG_HISTORY_START].reset_index(drop=True),
        "price": store.load("pse_price"),
        "actuals": store.load("pse_actuals"),
        "weather": store.load("weather_forecast"),
    }


def build_all(d: dict[str, pd.DataFrame] | None = None) -> dict[str, plots.plt.Figure]:
    d = d or load_inputs()
    rl = eda.residual_load(d["price"], d["actuals"])
    return {
        "price_history": plots.price_history(eda.monthly_price_band(d["ec"])),
        "negative_hours": plots.negative_hours(eda.negative_hours_by_year(d["ec"])),
        "duck_curve": plots.duck_curve(eda.intraday_profile(d["price"])),
        "price_heatmap": plots.price_heatmap(eda.hour_month_heatmap(d["price"])),
        "merit_order": plots.merit_order(
            rl, eda.binned_curve(rl, "residual_mw", "price_pln_mwh", 1000)
        ),
        "forecast_skill": plots.forecast_skill(eda.forecast_skill(d["actuals"], d["weather"])),
        "daily_spread": plots.spread(eda.monthly_spread(eda.daily_spread(d["price"]))),
    }


def build_backtest(results: pd.DataFrame | None = None) -> dict[str, plots.plt.Figure]:
    """Stage-3 figures from data/results/forecasts.parquet (run ``epf backtest`` first)."""
    from epf.backtest import metrics, runner

    res = runner.load_results() if results is None else results
    summary = metrics.summary(res, reference="naive_d1")
    order = list(summary.index)
    return {
        "model_errors": plots.model_errors(summary),
        "dm_test": plots.dm_heatmap(metrics.dm_matrix(res).loc[order, order]),
        "monthly_mae": plots.monthly_mae(res),
        "example_week": plots.example_week(res, pd.Timestamp("2026-04-13")),
    }


def main() -> None:
    figs = build_all()
    try:
        figs |= build_backtest()
    except FileNotFoundError:
        print("no backtest results yet: run `uv run epf backtest` for the model figures")
    for name, fig in figs.items():
        print(plots.save(fig, name))
        plots.plt.close(fig)


if __name__ == "__main__":
    main()
