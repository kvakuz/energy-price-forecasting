"""Build and execute notebooks/03_ml_uncertainty.ipynb: ``uv run python notebooks/build_ml.py``.

Needs the stored backtest forecasts: run ``uv run epf backtest`` first.
"""

from pathlib import Path

import nbformat as nbf
from nbconvert.preprocessors import ExecutePreprocessor

HERE = Path(__file__).parent
md, code = nbf.v4.new_markdown_cell, nbf.v4.new_code_cell

cells = [
    md("""# 03 · Machine learning and forecast uncertainty

**Questions for this notebook:** can gradient-boosted trees beat the LEAR benchmark, and can
we say *how uncertain* each forecast is, honestly enough to plan a battery on it?

Same rules as in notebook 02: point-in-time features, rolling origin, test period from
1 July 2025. LightGBM uses an expanding window and is refitted weekly; its hyper-parameters
and the choice of target (price level, not deviation from yesterday's mean) were fixed on a
validation period *before* the test period (April–June 2025)."""),
    code("""import pandas as pd
from IPython.display import display

from epf import plots
from epf.analysis.explain import shap_importance
from epf.backtest import metrics, runner
from epf.backtest import probabilistic as pr

res = runner.with_derived(runner.load_results())
point = res[~res["model"].str.endswith(("_cqr", "_conformal"))]
summary = metrics.summary(point, reference="naive_d1")
summary.round(3)"""),
    md("""## 1. Point forecasts

LightGBM (median of the quantile models) learns from every quarter-hour directly and uses the
weather forecasts of all eight locations. The ensemble is the plain average of LEAR and
LightGBM."""),
    code("""fig = plots.model_errors(summary)"""),
    code("""order = list(summary.index)
fig = plots.dm_heatmap(metrics.dm_matrix(point).loc[order, order])"""),
    code("""fig = plots.monthly_mae(point, models=("naive_d1", "lear", "lgbm"))"""),
    md("""In the autumn of 2026 prices rose above anything in the training data. Trees cannot
extrapolate, so LightGBM loses its edge over the linear LEAR in November and December: a
good argument for the ensemble, and for the monitoring of stage 6."""),
    md("""## 2. Probabilistic forecasts

For a battery the *distribution* matters, not only the median. Three candidates:

* **LightGBM quantiles**: seven models with the pinball loss (5% … 95%);
* **LightGBM + CQR**: conformalized quantile regression shifts each interval by the
  recent (last 56 days) conformity scores, so that its coverage is right;
* **LEAR + conformal**: LEAR point forecast + empirical quantiles of its recent errors.

Scores: the pinball loss averaged over the quantile levels (2 × pinball approximates the
CRPS), the share of actual prices inside the central intervals and their width. The first
28 test days are used to warm up the conformal methods."""),
    code("""prob = res[res["model"].isin(["lgbm", "lgbm_cqr", "lear_conformal"])]
ps = pr.prob_summary(prob)
print(f"{ps.attrs['n_days']} days")
ps.round(1)"""),
    code("""fig = plots.coverage(ps)"""),
    code("""dp = pr.daily_pinball(prob)
pairs = [("lgbm_cqr", "lgbm"), ("lgbm_cqr", "lear_conformal"), ("lgbm", "lear_conformal")]
pd.DataFrame(
    [(a, b, *metrics.dm_test(dp[a].to_numpy(), dp[b].to_numpy())) for a, b in pairs],
    columns=["A", "B", "DM stat", "p (A better)"],
).round(4)"""),
    code("""fig = plots.fan_chart(res, "lgbm_cqr", pd.Timestamp("2026-04-17"))"""),
    md("""## 3. What drives the forecast? (SHAP)

SHAP values of the median model fitted on all data, explained on a sample of test-period
quarter-hours, grouped (eight weather locations form one group)."""),
    code("""data = runner.feature_table()
imp, groups = shap_importance(data, data["day"].max() + pd.Timedelta(days=1), runner.TEST_START)
fig = plots.shap_groups(groups)
display(imp.head(12).round(1))"""),
    md("""## Takeaways

* LightGBM beats LEAR by ~8% MAE (DM p < 0.001); averaging both is slightly better still.
* Raw quantile models are **overconfident** (the 90% interval covers only ~75% of prices).
  Conformal calibration fixes most of it and improves the pinball loss significantly.
* After recent prices, the weather forecasts (solar, wind) are the main drivers, which is
  the merit-order story of the EDA learned by the model.
* The calibrated quantiles are the input for the stochastic battery optimisation of stage 5."""),
]

nb = nbf.v4.new_notebook(
    cells=cells, metadata={"kernelspec": {"name": "python3", "display_name": "Python 3"}}
)
ExecutePreprocessor(timeout=900, kernel_name="python3").preprocess(
    nb, {"metadata": {"path": str(HERE)}}
)
nbf.write(nb, HERE / "03_ml_uncertainty.ipynb")
print("wrote", HERE / "03_ml_uncertainty.ipynb")
