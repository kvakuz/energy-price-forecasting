# Energy Price Forecasting & Battery Arbitrage (Poland)

> 🚧 Work in progress

Forecasting **day-ahead electricity prices in Poland** and using those forecasts to operate a
**virtual battery energy storage system (BESS)**: charge when power is cheap, discharge when it is expensive,
and measure how much money the strategy would have made in a realistic backtest.

## Goals

1. **Data pipeline** – prices and system data (PSE, Energy-Charts) plus *point-in-time* weather forecasts (Open-Meteo).
2. **Forecasting** – baselines, LEAR benchmark, LightGBM, probabilistic (quantile) forecasts with conformal calibration.
3. **Honest backtesting** – rolling-origin evaluation using only information available before the D-1 12:00 gate closure.
4. **Battery optimisation** – linear programming schedule (capacity, power, efficiency, degradation cost),
   compared against perfect foresight and simple rule-based strategies.
5. **Dashboard** – interactive Streamlit app with forecasts and battery decisions.

## Project structure

```
src/epf/
├── data/       # downloading & cleaning
├── features/   # feature engineering
├── models/     # baselines, LightGBM, quantile models
├── backtest/   # rolling-origin backtest & metrics
└── battery/    # battery optimisation (LP)
notebooks/      # EDA & analysis
app/            # Streamlit dashboard
tests/
```

## Setup

Requires [uv](https://docs.astral.sh/uv/) and Python 3.13.

```bash
uv sync
uv run epf download   # download / update all data into data/raw (≈ 5 min the first time)
uv run epf check      # data quality report (gaps, duplicates, nulls)
uv run pytest         # tests (add -m "not network" to skip live API calls)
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
