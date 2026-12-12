"""The report is rendered on GitHub from committed tables: check they are complete."""

import json
from pathlib import Path

import pandas as pd

TABLES = Path(__file__).resolve().parents[1] / "report" / "tables"


def test_report_tables_are_present_and_consistent():
    key = json.loads((TABLES / "key_numbers.json").read_text())
    point = pd.read_csv(TABLES / "point_metrics.csv", index_col=0)
    battery = pd.read_csv(TABLES / "battery_summary.csv", index_col=0)
    assert key["mae"]["lgbm"] == round(point.loc["lgbm", "MAE"], 1)
    assert battery.loc["perfect", "% of perfect"] == 100
    # perfect foresight is an upper bound for every strategy
    assert (battery["PLN / MW / year"] <= battery.loc["perfect", "PLN / MW / year"] + 1e-6).all()
    for name in ("dm_pvalues", "prob_metrics", "battery_bootstrap"):
        assert len(pd.read_csv(TABLES / f"{name}.csv")) > 0
