# Energy Price Forecasting & Battery Arbitrage (Poland)

> 🚧 Work in progress

Forecasting **day-ahead electricity prices in Poland** and using those forecasts to operate a
**virtual battery energy storage system (BESS)**: charge when power is cheap, discharge when it is expensive,
and measure how much money the strategy would have made in a realistic backtest.

## Goals

1. **Data pipeline** – prices, load, wind/solar forecasts (PSE, Energy-Charts) and weather (Open-Meteo).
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
```

## Data sources

- [PSE](https://raporty.pse.pl/) – Polish TSO market data: RCE prices, load, day-ahead wind/solar forecasts
- [Energy-Charts](https://www.energy-charts.info/) – historical day-ahead prices (CC BY 4.0, Bundesnetzagentur | SMARD.de)
- [Open-Meteo](https://open-meteo.com/) – historical weather
