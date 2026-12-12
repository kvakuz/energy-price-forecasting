"""Export the small result tables that the Quarto report (report/index.qmd) is built from.

The backtests need the full data and take ~30 minutes, so the report does not recompute them:
``uv run epf report`` writes compact CSV/JSON summaries to ``report/tables/`` (committed),
and the website is rendered from those plus ``report/figures/``.
"""

from __future__ import annotations

import json
from pathlib import Path

TABLES_DIR = Path(__file__).resolve().parents[2] / "report" / "tables"

POINT_MODELS = ["ensemble", "lgbm", "lear", "naive_d1", "naive_weekly", "naive_d7"]
PROB_MODELS = ["lgbm_cqr", "lear_conformal", "lgbm"]
BATTERY_PAIRS = [
    ("point:lear", "point:naive_d1"),
    ("point:lgbm", "point:naive_d1"),
    ("point:lgbm", "point:lear"),
    ("point:ensemble", "point:lgbm"),
    ("stoch:lam=0", "point:lgbm"),
    ("stoch:lam=0.9", "stoch:lam=0"),
]


def export(out: Path = TABLES_DIR) -> dict[str, Path]:
    from epf.backtest import metrics, runner
    from epf.backtest import probabilistic as pr
    from epf.battery import backtest as bb

    out.mkdir(parents=True, exist_ok=True)
    res = runner.with_derived(runner.load_results())
    point = res[res["model"].isin(POINT_MODELS)]
    ps = metrics.summary(point, reference="naive_d1")
    dm = metrics.dm_matrix(point).loc[ps.index, ps.index]
    prob = pr.prob_summary(res[res["model"].isin(PROB_MODELS)])
    br = bb.load()
    bs = bb.summary(br)
    boot = bb.compare(br, BATTERY_PAIRS)

    files = {
        "point_metrics": ps.rename_axis("model"),
        "dm_pvalues": dm.rename_axis("model"),
        "prob_metrics": prob.rename_axis("model"),
        "battery_summary": bs.rename_axis("strategy"),
        "battery_bootstrap": boot,
    }
    paths = {}
    for name, df in files.items():
        paths[name] = out / f"{name}.csv"
        df.round(4).to_csv(paths[name], index=name != "battery_bootstrap")

    key = {
        "test_start": f"{point['day'].min():%Y-%m-%d}",
        "test_end": f"{point['day'].max():%Y-%m-%d}",
        "test_days": int(ps.attrs["n_days"]),
        "periods": int(ps.attrs["n_periods"]),
        "mae": {m: round(float(ps.loc[m, "MAE"]), 1) for m in ps.index},
        "rmae": {m: round(float(ps.loc[m, "rMAE"]), 3) for m in ps.index},
        "coverage_90": {m: round(float(prob.loc[m, "cover 90%"]), 1) for m in prob.index},
        "battery_days": int(bs.attrs["n_days"]),
        "battery": "1 MW / 2 MWh, 88% round trip, 40 PLN/MWh wear",
        "battery_pln_mw_year": {s: round(float(bs.loc[s, "PLN / MW / year"])) for s in bs.index},
        "battery_pct_perfect": {s: round(float(bs.loc[s, "% of perfect"]), 1) for s in bs.index},
    }
    paths["key_numbers"] = out / "key_numbers.json"
    paths["key_numbers"].write_text(json.dumps(key, indent=2) + "\n")
    return paths
