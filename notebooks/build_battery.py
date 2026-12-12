"""Build and execute notebooks/04_battery.ipynb: ``uv run python notebooks/build_battery.py``.

Needs the stored results: run ``uv run epf backtest`` and ``uv run epf battery`` first.
"""

from pathlib import Path

import nbformat as nbf
from nbconvert.preprocessors import ExecutePreprocessor

HERE = Path(__file__).parent
md, code = nbf.v4.new_markdown_cell, nbf.v4.new_code_cell

cells = [
    md("""# 04 · What is a forecast worth? Battery arbitrage in PLN

Forecast errors in PLN/MWh are abstract. Here every forecast drives the same battery and we
count the money.

**Battery:** 1 MW / 2 MWh, round-trip efficiency 88%, wear cost 40 PLN per MWh discharged,
50% state of charge at the start and end of every day (so days are independent).

**Market:** at the gate closure (D-1 12:00) the battery commits a 15-minute schedule for
day D and is paid the actual day-ahead prices (price taker, no intraday or balancing).

**Strategies** (`epf.battery`), each solved as a linear programme (HiGHS):

| Strategy | Schedule computed on |
|---|---|
| Perfect foresight | actual prices (upper bound, not achievable) |
| Naive / LEAR / LightGBM / Ensemble | that model's point forecast |
| Scenarios (risk neutral) | 56 joint price scenarios from the calibrated LightGBM quantiles |
| Scenarios, CVaR λ | maximise (1 − λ)·E[profit] + λ·CVaR10%[profit] over the scenarios |

Scenarios keep realistic intraday dependence with an empirical copula: scenario *k* re-uses
the pattern of where the actual prices fell inside the forecast distribution on one of the
last 56 days (Schaake shuffle). Note that with a linear profit the risk-neutral stochastic
programme equals the deterministic one on the *mean* scenario: the gain comes from using
the mean of a skewed distribution instead of its median."""),
    code("""import pandas as pd

from epf import plots
from epf.battery import backtest as bb

r = bb.load()
s = bb.summary(r)
print(f"{s.attrs['n_days']} days: {r['day'].min():%d %b %Y} – {r['day'].max():%d %b %Y}")
s.round(1)"""),
    code("""fig = plots.battery_value(s)"""),
    code("""fig = plots.cumulative_profit(r)"""),
    md("""## Are the differences real?

Daily profits are autocorrelated, so the confidence intervals come from a moving-block
bootstrap (7-day blocks, 5000 resamples) of the daily profit differences, in PLN per MW per
year."""),
    code("""pairs = [
    ("point:lear", "point:naive_d1"),
    ("point:lgbm", "point:naive_d1"),
    ("point:lgbm", "point:lear"),
    ("point:ensemble", "point:lgbm"),
    ("stoch:lam=0", "point:lgbm"),
    ("stoch:lam=0.3", "stoch:lam=0"),
]
bb.compare(r, pairs).round(3)"""),
    md("""## Risk vs. return

A larger CVaR weight trades expected profit for a better worst case: the battery trades
less aggressively on days when the scenarios disagree."""),
    code("""fig = plots.risk_return(s)"""),
    md("""## Takeaways

* A better forecast is worth real money: LightGBM earns ~75 thousand PLN per MW per year
  more than the naive forecast, and ~29 thousand more than LEAR (bootstrap intervals far
  from zero), about 78% of the perfect-foresight profit.
* Planning on calibrated scenarios (risk neutral) adds a small but significant gain over
  the LightGBM median (~4.5 thousand PLN/MW/year, 95% interval above zero).
* Risk aversion (CVaR) cuts the worst day from about −750 to −450 PLN, at a cost in
  average profit: a choice for the battery owner, which the model makes explicit.
* Limitations: price taker (a large battery would move prices), day-ahead only, simplified
  degradation; the next stage runs the whole pipeline live every day."""),
]

nb = nbf.v4.new_notebook(
    cells=cells, metadata={"kernelspec": {"name": "python3", "display_name": "Python 3"}}
)
ExecutePreprocessor(timeout=600, kernel_name="python3").preprocess(
    nb, {"metadata": {"path": str(HERE)}}
)
nbf.write(nb, HERE / "04_battery.ipynb")
print("wrote", HERE / "04_battery.ipynb")
