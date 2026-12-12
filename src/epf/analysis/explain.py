"""What drives the LightGBM forecast? SHAP values of the median model."""

from __future__ import annotations

import numpy as np
import pandas as pd

from epf.features.build import TARGET, feature_columns
from epf.models.gbm import LGBMQuantile


def feature_group(name: str) -> str:
    """Collapse the 60 features into readable groups (8 weather locations -> one group)."""
    if name.startswith(f"{TARGET}_d") or name.startswith("price_d1"):
        return (
            "Prices of D-1 (level, min, max, same time)"
            if "d1" in name
            else ("Prices of D-2 / D-7 (same time)")
        )
    if name.startswith("wx_wind"):
        return "Wind forecast"
    if name.startswith(("wx_shortwave", "wx_radiation", "wx_cloud")):
        return "Solar / cloud forecast"
    if name.startswith("wx_temperature"):
        return "Temperature forecast"
    if name.endswith("_d2") or name.startswith("residual"):
        return "PSE actuals of D-2 (demand, wind, solar)"
    if name in ("hour", "slot"):
        return "Time of day"
    return "Calendar (weekday, holiday, season)"


def shap_importance(
    data: pd.DataFrame, train_end: pd.Timestamp, sample_from: pd.Timestamp, n: int = 4000
) -> tuple[pd.DataFrame, pd.Series]:
    """Fit the median model on days < ``train_end`` and explain a random sample of rows from
    [``sample_from``, ``train_end``). Returns (mean |SHAP| per feature, per feature group)."""
    import shap

    model = LGBMQuantile(quantiles=(0.5,))
    model.fit(data[data["day"] < train_end])
    rows = data[(data["day"] >= sample_from) & (data["day"] < train_end)]
    X = rows[feature_columns(data)].sample(min(n, len(rows)), random_state=0)
    sv = shap.TreeExplainer(model.models[0.5]).shap_values(X)
    imp = pd.Series(np.abs(sv).mean(axis=0), index=X.columns).sort_values(ascending=False)
    groups = imp.groupby(imp.index.map(feature_group)).sum().sort_values(ascending=False)
    return imp.to_frame("mean_abs_shap"), groups
