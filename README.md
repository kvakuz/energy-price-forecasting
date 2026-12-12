# Energy Price Forecasting & Battery Arbitrage (Poland)

[![CI](https://github.com/kvakuz/energy-price-forecasting/actions/workflows/ci.yml/badge.svg)](https://github.com/kvakuz/energy-price-forecasting/actions/workflows/ci.yml)
[![Live forecast](https://github.com/kvakuz/energy-price-forecasting/actions/workflows/live.yml/badge.svg)](https://github.com/kvakuz/energy-price-forecasting/tree/live)

**What is a better electricity price forecast worth, in złoty?** This project forecasts
15-minute **day-ahead prices in Poland**, turns the forecasts into calibrated price scenarios and
lets a virtual **battery (BESS)** trade on them, in an honest backtest and live every morning.

📄 **[Report](https://kvakuz.github.io/energy-price-forecasting/)** ·
📈 **[Live track record](https://github.com/kvakuz/energy-price-forecasting/tree/live)** ·
📓 [Notebooks](notebooks/)

## Key results

Test period 1 Jul 2025 – 12 Dec 2026, rolling-origin backtest, only information available
before the day-ahead gate closure (D-1 12:00).

| | Naive "same time yesterday" | LEAR (literature benchmark) | **LightGBM** |
|---|---|---|---|
| Mean absolute error, PLN/MWh | 160 | 118 | **109** |
| 90% interval coverage (after conformal calibration) | – | 86% | **88%** |
| Battery profit, thousand PLN per MW per year | 324 | 370 | **398** (403 with scenarios) |
| Share of the perfect-foresight profit | 63% | 72% | **78%** |

* A better forecast is worth **≈ 75 thousand PLN per MW per year** over the naive one
  (moving-block bootstrap 95% CI: 61–90 thousand); every difference above is tested
  (Diebold–Mariano, bootstrap).
* Raw quantile models are overconfident (90% intervals cover 75%); **conformalized quantile
  regression** fixes it, and scenario-based battery planning adds a small, significant gain.
* The pipeline runs **live** on GitHub Actions: a forecast and a battery schedule are committed
  every day before the market closes, then scored once prices are published.

**What makes it different from a typical forecasting project**

1. **Point-in-time data**: weather *forecasts* issued two days ahead (not observations), PSE
   data lagged by its real publication delay, PSE's own revised forecasts excluded as leakage,
   and a perturbation test that proves no feature uses post-gate information.
2. **Value in money, not only error metrics**: the same battery LP is driven by every forecast.
3. **Uncertainty that is used**: calibrated quantiles → joint scenarios (empirical copula) →
   stochastic and CVaR-risk-averse battery schedules.
4. **Live paper trading** with an append-only track record.

## First findings (exploratory analysis)

Full analysis with code: [`notebooks/01_eda.ipynb`](notebooks/01_eda.ipynb).

**1. The duck curve makes a battery worth having.** Between April and September, solar pushes
midday prices down to ~130–190 PLN/MWh, while the evening peak reaches 800–1 000 PLN/MWh, a
gap of roughly 650–870 PLN/MWh every day.

<img src="report/figures/duck_curve.png" width="720" alt="Mean intraday price profile April-September by year">

**2. Price follows residual load (demand − wind − solar)** along a non-linear merit-order
curve (Spearman ρ = 0.75), so the forecasting problem is mostly a residual-load problem.

<img src="report/figures/merit_order.png" width="720" alt="Price against residual load">

**3. Point-in-time weather forecasts are informative.** Forecasts issued two days earlier
correlate 0.82 with actual wind generation and 0.92 with actual solar, so being honest about
information sets costs little accuracy.

<img src="report/figures/forecast_skill.png" width="720" alt="Weather forecasts vs actual wind and solar generation">

**4. A changing market.** Negative prices went from zero (before 2023) to ~300 hours a year,
and the median daily spread rose to 865 PLN/MWh in 2026. The benchmark to beat is
"same hour yesterday": MAE 143 PLN/MWh.

## Forecasting: an honest backtest

Every model is evaluated in a **rolling-origin backtest**: for each delivery day it is refitted
only on the days before it and fed only **point-in-time features**, i.e. information that was
public before the day-ahead gate closure (D-1 12:00). A perturbation test scrambles everything
published after the gate closure and checks that no feature of day D changes
(`tests/test_features.py`).

Test period: 1 Jul 2025 – 12 Dec 2026, 530 days, 50 884 quarter-hours.

<img src="report/figures/model_errors.png" width="720" alt="Mean absolute error of the benchmark models">

**LEAR** (LASSO regression per hour on lagged prices and point-in-time wind, solar and
temperature forecasts, Lago et al. 2021) cuts the error of the naive "same time yesterday"
forecast by **27%** (MAE 118 vs 160 PLN/MWh). The Diebold–Mariano test confirms the gain is
not luck (p < 0.001 against every naive model). Unlike in many other markets, the "weekly"
naive model is not better than yesterday's price in Poland (p = 0.42).

### Machine learning and honest uncertainty

**LightGBM** (quantile models on all 15-minute periods, point-in-time weather forecasts for
eight locations, weekly refit) improves on LEAR by another **8%** (MAE 109 vs 118 PLN/MWh,
DM p < 0.001); the average of the two models is best (107). Hyper-parameters were fixed on
a validation period before the test period.

<img src="report/figures/monthly_mae.png" width="720" alt="Monthly MAE of the naive model, LEAR and LightGBM">

Errors grow with the price level: in the autumn of 2026 prices rose above anything in the
training data, and the trees lose their edge over the linear LEAR, since they cannot extrapolate.

For a battery the whole distribution matters. Raw quantile models are **overconfident**: their
90% interval contains only 75% of the actual prices. **Conformalized quantile regression**
(recalibrated every day on the last 56 days) restores the coverage to 88% and lowers the
pinball loss significantly (DM p < 0.001).

<img src="report/figures/coverage.png" width="480" alt="Nominal vs actual coverage of prediction intervals">

<img src="report/figures/fan_chart.png" width="720" alt="Probabilistic forecast with 50/80/90% intervals">

SHAP values show what the model learned: after recent prices, the **solar and wind forecasts**
are the main drivers (the merit-order effect from the EDA). Details:
`notebooks/02_benchmarks.ipynb`, `notebooks/03_ml_uncertainty.ipynb`.

## What is a forecast worth? Battery arbitrage

Every forecast drives the same battery (1 MW / 2 MWh, 88% round-trip efficiency, wear cost
40 PLN/MWh). At the gate closure it commits a 15-minute charge/discharge schedule for the
next day, found by a linear programme, and is paid the actual day-ahead prices.
Test period: 26 Aug 2025 – 12 Dec 2026 (474 days).

<img src="report/figures/battery_value.png" width="720" alt="Annual battery profit per forecasting strategy">

* **A better forecast is worth real money.** LightGBM earns **≈ 75 thousand PLN per MW per
  year more** than the naive forecast and ≈ 29 thousand more than LEAR (moving-block bootstrap,
  95% intervals well above zero), capturing 78% of the perfect-foresight profit.
* **Uncertainty pays a little.** Planning on 56 joint price scenarios from the calibrated
  quantiles (empirical copula of past forecast errors) adds ≈ 4.5 thousand PLN/MW/year over the
  LightGBM median (95% interval above zero).
* **Risk has a price.** A CVaR-weighted objective cuts the worst day from −750 to −450 PLN at
  the cost of average profit, an explicit trade-off for the battery owner.

<img src="report/figures/risk_return.png" width="560" alt="Profit vs worst day for risk-averse strategies">

Limitations: price taker, day-ahead market only, simplified degradation. Details:
`notebooks/04_battery.ipynb`.

## Live paper trading

Backtests can be fooled, so the whole pipeline also runs **live**. Every morning before the
gate closure a GitHub Actions job (`.github/workflows/live.yml`) downloads the latest data,
forecasts tomorrow's 15-minute prices with calibrated LightGBM quantiles and commits a battery
schedule; once the prices are published, it scores the forecast and the schedule against the
naive benchmark and perfect foresight.

Results, the latest forecast and the running track record are on the
[`live` branch](https://github.com/kvakuz/energy-price-forecasting/tree/live): one commit per
day, so the history cannot be edited quietly. Inputs pass through the same point-in-time filter
as the backtest, so `uv run epf live --day 2026-12-06 --out /tmp/replay` replays any past day
exactly as it would have run.

## Project structure

```
src/epf/
├── data/       # downloading & cleaning
├── features/   # feature engineering
├── models/     # baselines, LightGBM, quantile models
├── backtest/   # rolling-origin backtest & metrics
├── battery/    # battery optimisation (LP)
├── analysis/   # exploratory analysis (pure functions)
├── plots.py    # figures
├── figures.py  # regenerate report/figures
├── live.py     # daily live run (epf live)
└── report.py   # tables for the Quarto report
notebooks/      # analysis notebooks (generated by notebooks/build_*.py)
report/         # Quarto website (index.qmd), figures/ and tables/
tests/
```

## Setup

Requires [uv](https://docs.astral.sh/uv/) and Python 3.13.

```bash
uv sync
uv run epf download   # download / update all data into data/raw (≈ 25 min the first time)
uv run epf check      # data quality report (gaps, duplicates, nulls)
uv run pytest         # tests (add -m "not network" to skip live API calls)
uv run epf backtest   # rolling-origin backtest of all models (≈ 30 min)
uv run epf evaluate   # error metrics, Diebold-Mariano tests, interval coverage
uv run epf battery    # battery arbitrage backtest on the stored forecasts (≈ 30 s)
uv run epf live       # forecast tomorrow + battery schedule, score past days (≈ 5 min)
uv run epf report     # export result tables, then: quarto render report
uv run python -m epf.figures        # regenerate README figures
uv run python notebooks/build_eda.py        # rebuild and execute the EDA notebook
uv run python notebooks/build_backtest.py   # rebuild and execute the benchmarks notebook
uv run python notebooks/build_ml.py         # rebuild and execute the ML / uncertainty notebook
uv run python notebooks/build_battery.py    # rebuild and execute the battery notebook
```

Data is stored as monthly Parquet files and can be queried with DuckDB:

```python
from epf.data.store import connect

connect().sql(
    "SELECT date_trunc('month', ts_utc) m, avg(price_pln_mwh) FROM pse_price GROUP BY m ORDER BY m"
)
```

## Data sources

| Source | Data | Since |
|---|---|---|
| [PSE](https://raporty.pse.pl/) (Polish TSO) | Day-ahead (SDAC) price in PLN – the forecasting target; actual load, wind and solar | Jun 2024 |
| [Energy-Charts](https://www.energy-charts.info/) | Long day-ahead price history for Poland, EUR/MWh (CC BY 4.0, Bundesnetzagentur \| SMARD.de) | 2016 |
| [Open-Meteo](https://open-meteo.com/) | Weather forecasts *as issued two days earlier* (previous model runs) | Mar 2024 |

**No look-ahead.** A day-ahead forecast for day D must only use information available before the
12:00 CET gate closure on D-1. PSE's own load/wind/solar forecasts are only served in their latest
(intraday-updated) version, so they are *not* used as features. Instead the model uses weather
forecasts issued ≥ 48 h before each target hour (always before the gate closure) and lagged actuals.

Raw data is downloaded by the script and not redistributed in this repository.
