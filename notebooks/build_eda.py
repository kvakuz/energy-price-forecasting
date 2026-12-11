"""Build and execute notebooks/01_eda.ipynb: ``uv run python notebooks/build_eda.py``.

The notebook is generated from this script so its narrative stays in version control as
plain text; all logic lives in ``epf.analysis.eda`` and ``epf.plots``.
"""

from pathlib import Path

import nbformat as nbf
from nbconvert.preprocessors import ExecutePreprocessor

HERE = Path(__file__).parent
md, code = nbf.v4.new_markdown_cell, nbf.v4.new_code_cell

cells = [
    md("""# 01 · Exploratory data analysis

**Question for this notebook:** what drives the Polish day-ahead price, and is there money
in moving energy through time with a battery?

Data (see `uv run epf download`):
* **PSE** day-ahead (SDAC) price in PLN, 15-min, from June 2024: the forecasting target
* **PSE** actual demand, wind and solar
* **Energy-Charts** price history in EUR, from 2018 (earlier years have gaps)
* **Open-Meteo** weather forecasts *issued two days before* each hour (point-in-time)

All timestamps are UTC period starts; anything about the time of day is shown in local
market time (Europe/Warsaw)."""),
    code("""import pandas as pd
from IPython.display import display

from epf import plots
from epf.analysis import eda
from epf.figures import load_inputs

d = load_inputs()
ec, price, actuals, weather = d["ec"], d["price"], d["actuals"], d["weather"]
{k: (len(v), v["ts_utc"].min(), v["ts_utc"].max()) for k, v in d.items()}"""),
    md("""## 1. A market that changed regime

Prices were stable around 50 €/MWh until 2020, exploded in the 2022 energy crisis, and
have stayed higher *and much more volatile* since. A model trained on 2018–2020 would
have learned a market that no longer exists, which is why the main backtest uses recent
data."""),
    code("""band = eda.monthly_price_band(ec)
fig = plots.price_history(band)
band.assign(year=band["month"].dt.year).groupby("year")[["mean", "p10", "p90"]].mean().round(1)"""),
    md("""## 2. Negative prices: from zero to hundreds of hours a year

Negative prices did not exist in Poland before 2023. They are now a regular feature of
sunny, windy weekends. For a battery they are the best possible moment to charge: it is
*paid* to take energy."""),
    code("""neg = eda.negative_hours_by_year(ec)
fig = plots.negative_hours(neg)
neg"""),
    md("""## 3. The duck curve

Solar pushes midday prices down, and prices then jump in the evening when solar disappears
and demand is still high. Between April and September the gap between the cheapest midday
hours and the evening peak is several hundred PLN/MWh every day. This is exactly the shape
a battery with two hours of storage can monetise: charge around 12:00–14:00, discharge
around 19:00–21:00.

(Before October 2025 the market had hourly prices, which is why the 2024–2025 lines are
steps.)"""),
    code("""profile = eda.intraday_profile(price)
fig = plots.duck_curve(profile)
summary = pd.DataFrame({
    "midday min": profile.loc[10:15].min(),
    "evening max": profile.loc[17:22].max(),
})
summary["gap"] = summary["evening max"] - summary["midday min"]
summary.round(0)"""),
    code("""fig = plots.price_heatmap(eda.hour_month_heatmap(price))"""),
    md("""## 4. What sets the price: residual load

The price is set by the most expensive power plant that is still needed. What thermal
plants must cover is the **residual load**: demand minus wind minus solar. The relation
is the classic merit-order curve: flat around zero when renewables cover almost
everything, rising through the coal fleet, then a steep tail when the system is tight.

For forecasting this means: **predict residual load well and most of the price follows.**
The curve is non-linear, which favours tree models (LightGBM) over a linear model."""),
    code("""rl = eda.residual_load(price, actuals)
curve = eda.binned_curve(rl, "residual_mw", "price_pln_mwh", 1000)
fig = plots.merit_order(rl, curve)
rl[["price_pln_mwh", "demand_mw", "wind_mw", "solar_mw", "residual_mw"]].corr(
    method="spearman")["price_pln_mwh"].round(3)"""),
    md("""## 5. Can we know wind and solar in advance, honestly?

PSE's own wind/solar forecasts are only available in their latest (intraday-updated)
version, so using them would leak information from after the gate closure. Instead we use
**weather forecasts issued two days earlier**, which were always known before the D-1 12:00
gate closure.

They already explain most of the variation in actual generation, so residual load can be
forecast from information that was really available at decision time."""),
    code("""skill = eda.forecast_skill(actuals, weather)
fig = plots.forecast_skill(skill)
pd.Series({
    "wind: corr(generation, forecast wind speed)": skill["wind_mw"].corr(skill["wind_speed"]),
    "solar: corr(generation, forecast radiation)": skill["solar_mw"].corr(skill["radiation"]),
    "demand: rank corr(demand, forecast temperature)": skill["demand_mw"].corr(
        skill["temperature"], method="spearman"),
}).round(3)"""),
    md("""## 6. Persistence and a first benchmark

Prices are strongly autocorrelated: tomorrow tends to look like today, and like the same
day last week. The naive forecast *"same hour yesterday"* is valid for day-ahead use,
because yesterday's prices were published the day before, before today's gate closure.
Its error is the bar every model in stage 3 has to clear."""),
    code("""pd.DataFrame({
    "autocorrelation": eda.autocorrelation(price, [24, 48, 168]),
    "naive MAE, PLN/MWh": {lag: eda.naive_mae(price, lag) for lag in [24, 48, 168]},
}).rename_axis("lag, hours").round(3)"""),
    md("""## 7. The battery's opportunity

The daily spread (most expensive minus cheapest period of the day) is the upper bound of
what one full battery cycle can earn per MWh before efficiency losses. It is large, and it
has grown in 2026."""),
    code("""spread = eda.daily_spread(price)
fig = plots.spread(eda.monthly_spread(spread))
spread.groupby(spread["day"].dt.year)["spread"].describe()[["50%", "75%", "max"]].round(0)"""),
    md("""## Takeaways for the next stages

1. **Use recent data for the main backtest.** The market changed regime in 2021–2022 and
   again with the solar build-out; 2018–2020 behaves differently.
2. **Residual load is the key driver**, and the price–load relation is non-linear
   → tree models, with residual-load features built from point-in-time weather forecasts.
3. **Point-in-time inputs are informative.** Weather forecasts issued two days earlier
   correlate 0.8–0.9 with actual wind and solar, so honesty about information sets costs
   little accuracy.
4. **Benchmark to beat:** "same hour yesterday".
5. **The battery case is real:** a midday–evening gap of several hundred PLN/MWh and a
   growing daily spread. The question for stage 5 is how much of it a forecast-driven
   battery actually captures."""),
]

nb = nbf.v4.new_notebook(cells=cells)
nb.metadata["kernelspec"] = {"name": "python3", "display_name": "Python 3", "language": "python"}
ExecutePreprocessor(timeout=600, kernel_name="python3").preprocess(nb, {"metadata": {"path": HERE}})
out = HERE / "01_eda.ipynb"
nbf.write(nb, out)
print(f"wrote {out}")
