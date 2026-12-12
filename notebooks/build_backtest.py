"""Build and execute notebooks/02_benchmarks.ipynb: ``uv run python notebooks/build_backtest.py``.

Needs the stored backtest forecasts: run ``uv run epf backtest`` first.
"""

from pathlib import Path

import nbformat as nbf
from nbconvert.preprocessors import ExecutePreprocessor

HERE = Path(__file__).parent
md, code = nbf.v4.new_markdown_cell, nbf.v4.new_code_cell

cells = [
    md("""# 02 · Benchmarks and an honest backtest

**Question for this notebook:** how well can the next day's prices be forecast with
simple, well-known methods? These numbers are the bar every later model must clear.

Setup:
* **Point-in-time features** (`epf.features.build`): for delivery day D only data known
  before the gate closure (D-1 12:00 local) is used. Prices of D-1 are already published
  on D-2, PSE actuals are used with a two-day lag, weather comes from forecasts issued
  two days ahead. A perturbation test scrambles everything after the gate closure and
  checks that no feature changes (`tests/test_features.py`).
* **Rolling origin** (`epf.backtest.engine`): each test day is forecast by a model fitted
  only on the days before it, exactly as it would run in production.
* **Test period:** from 1 July 2025 (after a full year of calibration data) to the latest
  available day, evaluated on 15-minute delivery periods in PLN/MWh."""),
    code("""import pandas as pd
from IPython.display import display

from epf import plots
from epf.backtest import metrics, runner

res = runner.load_results()
res = res[res["model"].isin(["naive_d1", "naive_d7", "naive_weekly", "lear"])]
summary = metrics.summary(res, reference="naive_d1")
print(f"{summary.attrs['n_days']} test days, {summary.attrs['n_periods']:,} periods")
summary.round(3)"""),
    md("""## 1. The models

| Model | Forecast for day D |
|---|---|
| Naive (D-1) | the price at the same time yesterday |
| Naive (D-7) | the price at the same time one week ago |
| Naive (weekly) | D-7 on Mondays, Saturdays and Sundays, D-1 otherwise (Nowotarski & Weron) |
| LEAR | 24 LASSO regressions, one per hour (details below) |

LEAR inputs: asinh-transformed prices of D-1, D-2, D-3 and D-7, point-in-time wind,
solar and temperature forecasts, weekday dummies; refitted every day on the last 364 days.

LEAR (Lago et al., 2021) is the open-source reference model in the electricity price
forecasting literature: a model that cannot beat it is not worth its complexity."""),
    code("""fig = plots.model_errors(summary)"""),
    md("""## 2. Are the differences real? Diebold–Mariano tests

A lower MAE on one sample can be luck. The Diebold–Mariano test compares the daily mean
absolute errors of two models; the variance uses a Newey–West (HAC) estimator because
errors on neighbouring days are correlated. A cell is the p-value that the **row** model
is more accurate than the **column** model."""),
    code("""order = list(summary.index)
pvals = metrics.dm_matrix(res).loc[order, order]
fig = plots.dm_heatmap(pvals)"""),
    md("""## 3. Stability over time and a look at the forecasts"""),
    code("""fig = plots.monthly_mae(res)"""),
    code("""fig = plots.example_week(res, pd.Timestamp("2026-04-13"))"""),
    code("""# Where are the errors largest? MAE by local hour of day.
r = res.assign(
    ae=(res["y"] - res["yhat"]).abs(),
    hour=res["ts_utc"].dt.tz_convert("Europe/Warsaw").dt.hour,
)
display(r.pivot_table(index="hour", columns="model", values="ae").round(0).T)"""),
    md("""## Takeaways

* All numbers come from a strict rolling-origin backtest with point-in-time inputs, so they
  are what the models would have achieved live.
* The weekly naive model is the stronger of the naive benchmarks; LEAR with weather
  forecasts is the benchmark to beat in the next stage (gradient boosting, probabilistic
  forecasts).
* Errors are largest in the evening peak and on sunny/windy days when prices collapse:
  exactly the hours that decide the profit of a battery (stage 5)."""),
]

nb = nbf.v4.new_notebook(
    cells=cells, metadata={"kernelspec": {"name": "python3", "display_name": "Python 3"}}
)
ExecutePreprocessor(timeout=600, kernel_name="python3").preprocess(
    nb, {"metadata": {"path": str(HERE)}}
)
nbf.write(nb, HERE / "02_benchmarks.ipynb")
print("wrote", HERE / "02_benchmarks.ipynb")
