"""Static matplotlib figures for the notebooks, README and report.

Colours: validated categorical order (blue, orange, aqua), a one-hue blue sequential ramp
for densities and heatmaps, neutral inks for text and axes.
"""

from __future__ import annotations

from pathlib import Path

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from matplotlib.colors import LinearSegmentedColormap
from matplotlib.ticker import FuncFormatter

FIG_DIR = Path(__file__).resolve().parents[2] / "report" / "figures"

BLUE, ORANGE, AQUA = "#257de0", "#f47230", "#00b894"
SERIES = (BLUE, ORANGE, AQUA)
INK, INK_2, GRID, BASE = "#191919", "#666666", "#e7e7e7", "#c2c2c2"
BLUE_RAMP = LinearSegmentedColormap.from_list(
    "blue_seq", ["#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"]
)
THOUSANDS = FuncFormatter(lambda v, _: f"{v:,.0f}".replace(",", " "))


def _style(ax: plt.Axes, title: str, subtitle: str, grid: str | None = "y") -> None:
    ax.set_title(title, loc="left", fontsize=13, color=INK, fontweight="bold", pad=24)
    ax.text(0, 1.02, subtitle, transform=ax.transAxes, fontsize=9.5, color=INK_2, va="bottom")
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_color(BASE)
    ax.tick_params(colors=INK_2, labelsize=9)
    if grid:
        ax.grid(axis=grid, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)


def _label(ax: plt.Axes, x: str = "", y: str = "") -> None:
    ax.set_xlabel(x, color=INK_2, fontsize=9.5)
    ax.set_ylabel(y, color=INK_2, fontsize=9.5)


def save(fig: plt.Figure, name: str, fig_dir: Path | None = None) -> Path:
    path = (fig_dir or FIG_DIR) / f"{name}.png"
    path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(path, dpi=160, bbox_inches="tight", facecolor="white")
    return path


def price_history(band: pd.DataFrame) -> plt.Figure:
    """Monthly mean day-ahead price with the P10-P90 band of hourly prices."""
    fig, ax = plt.subplots(figsize=(9, 4.4))
    ax.fill_between(band["month"], band["p10"], band["p90"], color=BLUE, alpha=0.18, lw=0)
    ax.plot(band["month"], band["mean"], color=BLUE, lw=2)
    ax.axhline(0, color=BASE, lw=1)
    notes = []
    crisis = band[band["month"].dt.year == 2022]
    if not crisis.empty:
        peak = crisis.loc[crisis["mean"].idxmax()]
        notes.append(
            (peak, f"Energy crisis\n{peak['month']:%b %Y}: {peak['mean']:.0f} €/MWh", (25, 10))
        )
    last = band.iloc[-1]
    notes.append(
        (last, f"{last['month']:%b %Y} (month to date)\n{last['mean']:.0f} €/MWh", (-150, 25))
    )
    for row, text, offset in notes:
        ax.annotate(
            text,
            (row["month"], row["mean"]),
            xytext=offset,
            textcoords="offset points",
            fontsize=9,
            color=INK,
            arrowprops=dict(arrowstyle="-", color=INK_2, lw=0.8),
        )
    ax.text(
        band["month"].iloc[3],
        band["p90"].iloc[:12].max() + 15,
        "P10–P90 of hourly prices",
        fontsize=9,
        color=INK_2,
    )
    _style(ax, "Polish day-ahead price, 2018–2026", "Monthly mean of hourly prices, EUR/MWh")
    _label(ax, y="EUR/MWh")
    ax.xaxis.set_major_locator(mdates.YearLocator())
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    return fig


def negative_hours(neg: pd.DataFrame) -> plt.Figure:
    fig, ax = plt.subplots(figsize=(8, 4))
    ax.bar(neg["year"], neg["negative_hours"], color=BLUE, width=0.6)
    for x, v in zip(neg["year"], neg["negative_hours"], strict=True):
        if v > 0:
            ax.text(x, v + 6, f"{v:.0f} h", ha="center", fontsize=9, color=INK)
    _style(
        ax,
        "Negative prices went from zero to ~300 hours a year",
        "Hours per year with a negative day-ahead price in Poland (15-min periods count as ¼ h); "
        "2026 to date",
    )
    ax.set_xticks(neg["year"])
    _label(ax, y="hours")
    return fig


def duck_curve(profile: pd.DataFrame) -> plt.Figure:
    """Average intraday price profile, April–September, one line per year."""
    fig, ax = plt.subplots(figsize=(9, 4.6))
    ends = []
    for (year, s), color in zip(profile.items(), SERIES, strict=False):
        ax.plot(s.index, s.to_numpy(), color=color, lw=2, label=str(year))
        ax.plot([s.index[-1]], [s.iloc[-1]], marker="o", ms=4, color=color)
        ends.append([float(s.iloc[-1]), str(year)])
    # Direct labels at the line ends, pushed apart so they never overlap.
    ends.sort()
    min_gap = 0.045 * (profile.max().max() - min(0, profile.min().min()))
    for i in range(1, len(ends)):
        ends[i][0] = max(ends[i][0], ends[i - 1][0] + min_gap)
    for y, year in ends:
        ax.text(24.25, y, year, color=INK, fontsize=9, va="center")
    leg = ax.legend(loc="upper left", frameon=False, fontsize=9, ncols=len(ends))
    for t in leg.get_texts():
        t.set_color(INK)
    ax.axhline(0, color=BASE, lw=1)
    ax.axvspan(10, 15, color=GRID, alpha=0.6, lw=0)
    ax.text(
        12.5,
        ax.get_ylim()[1] * 0.95,
        "solar\nmidday",
        ha="center",
        va="top",
        fontsize=9,
        color=INK_2,
    )
    _style(
        ax,
        "The duck curve: cheap solar middays, expensive evenings",
        "Mean day-ahead price by local time of day, April–September, PLN/MWh",
    )
    ax.set_xticks(range(0, 25, 3))
    ax.set_xlim(0, 25.5)
    ax.xaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:02.0f}:00"))
    _label(ax, x="local time (Europe/Warsaw)", y="PLN/MWh")
    return fig


def price_heatmap(table: pd.DataFrame) -> plt.Figure:
    fig, ax = plt.subplots(figsize=(8, 5.4))
    im = ax.imshow(table.to_numpy(), aspect="auto", cmap=BLUE_RAMP, origin="upper")
    ax.set_xticks(
        range(12),
        ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"],
    )
    ax.set_yticks(range(0, 24, 3), [f"{h:02d}:00" for h in range(0, 24, 3)])
    cb = fig.colorbar(im, ax=ax, shrink=0.85)
    cb.ax.tick_params(colors=INK_2, labelsize=8)
    cb.outline.set_visible(False)
    cb.set_label("PLN/MWh", color=INK_2, fontsize=9)
    _style(
        ax,
        "When is power cheap?",
        "Mean price by local hour and month, PLN/MWh (Jun–Dec average 3 years, Jan–May 2)",
        grid=None,
    )
    for side in ("left", "bottom"):
        ax.spines[side].set_visible(False)
    return fig


def merit_order(df: pd.DataFrame, curve: pd.DataFrame) -> plt.Figure:
    """Price against residual load (demand minus wind and solar)."""
    fig, ax = plt.subplots(figsize=(9, 5))
    hb = ax.hexbin(
        df["residual_mw"] / 1000,
        df["price_pln_mwh"],
        gridsize=60,
        cmap=BLUE_RAMP,
        mincnt=3,
        bins="log",
        linewidths=0,
    )
    ax.plot(curve["x"] / 1000, curve["median"], color=ORANGE, lw=2.2)
    last = curve.iloc[-1]
    ax.text(last["x"] / 1000 + 0.3, last["median"], "median", color=INK, fontsize=9, va="center")
    ax.axhline(0, color=BASE, lw=1)
    cb = fig.colorbar(hb, ax=ax, shrink=0.85)
    cb.ax.tick_params(colors=INK_2, labelsize=8)
    cb.outline.set_visible(False)
    cb.set_label("15-min periods (log)", color=INK_2, fontsize=9)
    _style(
        ax,
        "Price follows residual load (the merit order)",
        "Each 15-min period, Jun 2024 – Dec 2026. Residual load = demand − wind − solar",
        grid=None,
    )
    ax.yaxis.set_major_formatter(THOUSANDS)
    _label(ax, x="residual load, GW", y="PLN/MWh")
    return fig


def forecast_skill(df: pd.DataFrame) -> plt.Figure:
    """Point-in-time weather forecasts (issued 2 days ahead) vs actual generation."""
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.6))
    panels = [
        (
            "wind_speed",
            "wind_mw",
            "Wind: forecast wind speed at 100 m (km/h)",
            "wind generation, GW",
        ),
        ("radiation", "solar_mw", "Solar: forecast radiation (W/m²)", "solar generation, GW"),
    ]
    for ax, (x, y, xl, yl) in zip(axes, panels, strict=True):
        ax.hexbin(
            df[x], df[y] / 1000, gridsize=45, cmap=BLUE_RAMP, mincnt=2, bins="log", linewidths=0
        )
        r = np.corrcoef(df[x], df[y])[0, 1]
        ax.text(
            0.03,
            0.95,
            f"r = {r:.2f}",
            transform=ax.transAxes,
            fontsize=11,
            color=INK,
            fontweight="bold",
            va="top",
        )
        for side in ("top", "right"):
            ax.spines[side].set_visible(False)
        for side in ("left", "bottom"):
            ax.spines[side].set_color(BASE)
        ax.tick_params(colors=INK_2, labelsize=9)
        _label(ax, x=xl, y=yl)
    fig.suptitle(
        "Weather forecasts made two days earlier already explain most of wind and solar",
        x=0.06,
        ha="left",
        fontsize=13,
        fontweight="bold",
        color=INK,
        y=1.04,
    )
    fig.text(
        0.06,
        0.965,
        "Hourly, Jun 2024 – Dec 2026. Forecasts are point-in-time: issued "
        "before the day-ahead gate closure",
        fontsize=9.5,
        color=INK_2,
    )
    return fig


def spread(monthly: pd.DataFrame) -> plt.Figure:
    """Median daily max–min price spread per month, with the interquartile range."""
    fig, ax = plt.subplots(figsize=(9, 4.4))
    x = monthly["month"]
    ax.bar(x, monthly["median"], width=20, color=BLUE)
    ax.vlines(x, monthly["p25"], monthly["p75"], color=INK_2, lw=1)
    _style(
        ax,
        "The battery's opportunity: daily price spread",
        "Median of daily (max − min) day-ahead price per month, PLN/MWh; lines = interquartile "
        f"range. Last month to {monthly.attrs.get('last_day', 'date')}",
    )
    ax.yaxis.set_major_formatter(THOUSANDS)
    ax.xaxis.set_major_locator(mdates.MonthLocator(bymonth=(1, 7)))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))
    _label(ax, y="PLN/MWh")
    return fig


# --- stage 3: benchmark backtest -------------------------------------------------------
MODEL_LABELS = {
    "lear": "LEAR",
    "naive_weekly": "Naive (weekly)",
    "naive_d1": "Naive (D-1)",
    "naive_d7": "Naive (D-7)",
}


def model_errors(summary: pd.DataFrame) -> plt.Figure:
    """MAE per model (horizontal bars, best on top) with rMAE vs the D-1 naive."""
    s = summary.sort_values("MAE", ascending=False)
    fig, ax = plt.subplots(figsize=(8, 0.6 * len(s) + 1.6))
    labels = [MODEL_LABELS.get(m, m) for m in s.index]
    ax.barh(labels, s["MAE"], color=BLUE, height=0.55)
    for y, (mae_v, r) in enumerate(zip(s["MAE"], s["rMAE"], strict=True)):
        ax.text(
            mae_v + s["MAE"].max() * 0.01,
            y,
            f"{mae_v:.0f} PLN/MWh  ·  rMAE {r:.2f}",
            va="center",
            fontsize=9,
            color=INK,
        )
    ax.set_xlim(0, s["MAE"].max() * 1.45)
    n_days = summary.attrs.get("n_days", "")
    _style(
        ax,
        "Forecast models: mean absolute error",
        f"Rolling-origin backtest, {n_days} delivery days, 15-min periods. "
        "rMAE = MAE / MAE of Naive (D-1)",
        grid="x",
    )
    _label(ax, x="MAE, PLN/MWh")
    return fig


def dm_heatmap(pvalues: pd.DataFrame) -> plt.Figure:
    """Diebold-Mariano p-values: cell (row, column) tests 'row is more accurate than column'."""
    order = list(pvalues.index)
    labels = [MODEL_LABELS.get(m, m) for m in order]
    p = pvalues.loc[order, order].to_numpy()
    fig, ax = plt.subplots(figsize=(6.4, 5.2))
    shown = np.where(np.isnan(p), np.nan, np.clip(p, 0, 0.1))
    cmap = LinearSegmentedColormap.from_list("dm", ["#0e3d7e", "#338ced", "#cce3fd", "#ffffff"])
    cmap.set_bad("#f2f2f2")
    ax.imshow(shown, cmap=cmap, vmin=0, vmax=0.1)
    for i in range(len(order)):
        for j in range(len(order)):
            if i == j:
                continue
            v = p[i, j]
            txt = "<0.001" if v < 0.001 else f"{v:.3f}"
            ax.text(
                j, i, txt, ha="center", va="center", fontsize=9, color="white" if v < 0.03 else INK
            )
    ax.set_xticks(range(len(order)), labels, rotation=30, ha="right")
    ax.set_yticks(range(len(order)), labels)
    ax.tick_params(colors=INK_2, labelsize=9, length=0)
    for side in ax.spines.values():
        side.set_visible(False)
    _style(
        ax,
        "Which differences are real? (Diebold–Mariano)",
        "p-value that the ROW model is more accurate than the COLUMN model;\n"
        "dark = significant, daily mean absolute errors, HAC variance",
        grid=None,
    )
    ax.set_title(
        ax.get_title(loc="left"), loc="left", fontsize=13, color=INK, fontweight="bold", pad=40
    )
    for side in ax.spines.values():
        side.set_visible(False)
    return fig


def monthly_mae(
    results: pd.DataFrame, models: tuple[str, ...] = ("naive_d1", "lear")
) -> plt.Figure:
    """Monthly MAE of selected models: does the advantage hold over time?"""
    r = results[results["model"].isin(models)].copy()
    r["ae"] = (r["y"] - r["yhat"]).abs()
    m = r.groupby([r["day"].dt.to_period("M"), "model"])["ae"].mean().unstack()
    m.index = m.index.to_timestamp()
    fig, ax = plt.subplots(figsize=(9, 4.4))
    for model, color in zip(models, SERIES, strict=False):
        ax.plot(
            m.index,
            m[model],
            color=color,
            lw=2,
            marker="o",
            ms=4,
            label=MODEL_LABELS.get(model, model),
        )
    ax.legend(loc="upper left", frameon=False, fontsize=9)
    ax.set_ylim(0, None)
    last = r["day"].max()
    note = "" if last.is_month_end else f" (last month to {last:%d %b})"
    _style(ax, "Error over time", f"Monthly mean absolute error, PLN/MWh{note}")
    ax.xaxis.set_major_locator(mdates.MonthLocator(bymonth=(1, 4, 7, 10)))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))
    _label(ax, y="MAE, PLN/MWh")
    return fig


def example_week(
    results: pd.DataFrame, start: pd.Timestamp, models=("lear", "naive_d1")
) -> plt.Figure:
    """Actual price vs. forecasts for one week (local time)."""
    end = start + pd.Timedelta(days=7)
    r = results[(results["day"] >= start) & (results["day"] < end)]
    t = lambda s: s.dt.tz_convert("Europe/Warsaw").dt.tz_localize(None)  # noqa: E731
    actual = r.drop_duplicates("ts_utc").sort_values("ts_utc")
    fig, ax = plt.subplots(figsize=(10, 4.4))
    ax.plot(t(actual["ts_utc"]), actual["y"], color=INK, lw=1.6, label="Actual")
    for model, color in zip(models, SERIES, strict=False):
        m = r[r["model"] == model].sort_values("ts_utc")
        ax.plot(
            t(m["ts_utc"]), m["yhat"], color=color, lw=1.6, label=MODEL_LABELS.get(model, model)
        )
    ax.axhline(0, color=BASE, lw=0.8)
    ax.legend(loc="upper left", ncol=3, frameon=False, fontsize=9)
    _style(ax, "One week of forecasts", f"Week from {start:%d %b %Y}, 15-min periods, PLN/MWh")
    ax.xaxis.set_major_locator(mdates.DayLocator())
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%a %d"))
    _label(ax, y="PLN/MWh")
    return fig


# --- stage 4: machine learning and uncertainty ---------------------------------------------
MODEL_LABELS |= {
    "lgbm": "LightGBM",
    "lgbm_cqr": "LightGBM + CQR",
    "lear_conformal": "LEAR + conformal",
    "ensemble": "Ensemble (LEAR + LightGBM)",
}


def fan_chart(results: pd.DataFrame, model: str, start: pd.Timestamp, days: int = 3) -> plt.Figure:
    """Actual price and the model's 50% / 80% / 90% central intervals."""
    end = start + pd.Timedelta(days=days)
    r = results[(results["model"] == model) & (results["day"] >= start) & (results["day"] < end)]
    r = r.sort_values("ts_utc")
    t = r["ts_utc"].dt.tz_convert("Europe/Warsaw").dt.tz_localize(None)
    fig, ax = plt.subplots(figsize=(10, 4.4))
    for (lo, hi), color, label in [
        (("q05", "q95"), "#cce3fd", "90% interval"),
        (("q10", "q90"), "#91c3f8", "80% interval"),
        (("q25", "q75"), "#338ced", "50% interval"),
    ]:
        ax.fill_between(t, r[lo], r[hi], color=color, lw=0, label=label, step="post")
    ax.plot(t, r["y"], color=INK, lw=1.4, label="Actual", drawstyle="steps-post")
    ax.axhline(0, color=BASE, lw=0.8)
    ax.legend(loc="upper left", ncol=4, frameon=False, fontsize=9)
    _style(
        ax,
        f"Probabilistic forecast: {MODEL_LABELS.get(model, model)}",
        f"{days} days from {start:%d %b %Y}, 15-min periods, PLN/MWh",
    )
    ax.xaxis.set_major_locator(mdates.DayLocator())
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%a %d %b"))
    _label(ax, y="PLN/MWh")
    return fig


def coverage(summary: pd.DataFrame) -> plt.Figure:
    """Nominal vs. actual coverage of central intervals (calibration)."""
    levels = sorted(int(c.split()[1][:-1]) for c in summary.columns if c.startswith("cover"))
    fig, ax = plt.subplots(figsize=(6.4, 5))
    ax.plot([30, 100], [30, 100], color=BASE, lw=1, ls="--")
    ax.text(97, 93, "perfect\ncalibration", color=INK_2, fontsize=8.5, ha="right", va="top")
    for model, color in zip(summary.index, SERIES, strict=False):
        cov = [summary.loc[model, f"cover {lv}%"] for lv in levels]
        ax.plot(
            levels, cov, color=color, lw=2, marker="o", ms=6, label=MODEL_LABELS.get(model, model)
        )
    ax.set_xlim(30, 100)
    ax.set_ylim(30, 100)
    ax.set_xticks(levels)
    ax.legend(loc="upper left", frameon=False, fontsize=9)
    _style(
        ax,
        "Are the intervals honest?",
        "Share of actual prices inside the central interval, %",
        grid="both",
    )
    _label(ax, x="Nominal coverage, %", y="Actual coverage, %")
    return fig


def shap_groups(groups: pd.Series) -> plt.Figure:
    """Mean |SHAP| by feature group: what moves the forecast."""
    g = groups.sort_values()
    fig, ax = plt.subplots(figsize=(8, 0.5 * len(g) + 1.6))
    ax.barh(g.index, g.to_numpy(), color=BLUE, height=0.55)
    for y, v in enumerate(g.to_numpy()):
        ax.text(v + g.max() * 0.01, y, f"{v:.0f}", va="center", fontsize=9, color=INK)
    ax.set_xlim(0, g.max() * 1.15)
    _style(
        ax,
        "What drives the LightGBM forecast?",
        "Mean |SHAP value| by feature group, PLN/MWh of the median forecast",
        grid="x",
    )
    _label(ax, x="Mean |SHAP|, PLN/MWh")
    return fig


# --- stage 5: battery arbitrage ---------------------------------------------------------------
STRATEGY_LABELS = {
    "perfect": "Perfect foresight",
    "point:naive_d1": "Naive (D-1)",
    "point:lear": "LEAR",
    "point:lgbm": "LightGBM",
    "point:ensemble": "Ensemble",
    "stoch:lam=0": "Scenarios (risk neutral)",
    "stoch:lam=0.3": "Scenarios, CVaR λ=0.3",
    "stoch:lam=0.6": "Scenarios, CVaR λ=0.6",
    "stoch:lam=0.9": "Scenarios, CVaR λ=0.9",
}


def battery_value(summary: pd.DataFrame) -> plt.Figure:
    """Annual profit per strategy, with the share of the perfect-foresight profit."""
    s = summary.sort_values("PLN / MW / year")
    fig, ax = plt.subplots(figsize=(8.5, 0.5 * len(s) + 1.6))
    colors = [BASE if k == "perfect" else BLUE for k in s.index]
    vals = s["PLN / MW / year"].to_numpy() / 1000
    ax.barh([STRATEGY_LABELS.get(k, k) for k in s.index], vals, color=colors, height=0.55)
    for y, (v, pct) in enumerate(zip(vals, s["% of perfect"], strict=True)):
        ax.text(
            v + vals.max() * 0.01, y, f"{v:.0f}k  ·  {pct:.0f}%", va="center", fontsize=9, color=INK
        )
    ax.set_xlim(0, vals.max() * 1.2)
    _style(
        ax,
        "What is a better forecast worth?",
        f"Battery 1 MW / 2 MWh, day-ahead arbitrage, {summary.attrs.get('n_days', '')} days; "
        "thousand PLN per year and % of perfect foresight",
        grid="x",
    )
    _label(ax, x="Profit, thousand PLN per MW per year")
    return fig


def risk_return(summary: pd.DataFrame) -> plt.Figure:
    """Mean profit vs. worst day for the scenario strategies (CVaR weight lambda)."""
    stoch = [k for k in summary.index if k.startswith("stoch:")]
    pts = [k for k in ("point:lgbm", "point:lear", "point:naive_d1") if k in summary.index]
    fig, ax = plt.subplots(figsize=(7.5, 4.8))
    x = summary.loc[stoch, "worst day PLN"]
    y = summary.loc[stoch, "PLN / MW / year"] / 1000
    ax.plot(x, y, color=BLUE, lw=2, marker="o", ms=7, label="Scenarios, increasing CVaR weight")
    for k in stoch:
        ax.annotate(
            f"λ={k.split('=')[1]}",
            (x[k], y[k]),
            xytext=(6, 6),
            textcoords="offset points",
            fontsize=8.5,
            color=INK_2,
        )
    for k, color in zip(pts, (ORANGE, AQUA, INK_2), strict=False):
        ax.plot(
            summary.loc[k, "worst day PLN"],
            summary.loc[k, "PLN / MW / year"] / 1000,
            marker="s",
            ms=7,
            ls="none",
            color=color,
            label=STRATEGY_LABELS[k],
        )
    ax.legend(loc="upper left", frameon=False, fontsize=9)
    _style(
        ax,
        "Risk vs. return",
        "Annual profit vs. the worst single day, battery 1 MW / 2 MWh",
        grid="both",
    )
    _label(ax, x="Worst day, PLN (further right = safer)", y="Profit, thousand PLN / MW / year")
    return fig


def cumulative_profit(
    results: pd.DataFrame,
    strategies=("perfect", "stoch:lam=0", "point:lgbm", "point:lear", "point:naive_d1"),
) -> plt.Figure:
    p = results.pivot_table(index="day", columns="strategy", values="profit_pln").sort_index()
    c = p[list(strategies)].cumsum() / 1000
    fig, ax = plt.subplots(figsize=(9, 4.6))
    colors = [BASE, BLUE, ORANGE, AQUA, INK_2]
    for k, color in zip(strategies, colors, strict=False):
        ax.plot(c.index, c[k], color=color, lw=2, label=STRATEGY_LABELS.get(k, k))
    ax.legend(loc="upper left", frameon=False, fontsize=9)
    _style(ax, "Cumulative profit of a 1 MW / 2 MWh battery", "Thousand PLN, day-ahead only")
    ax.xaxis.set_major_locator(mdates.MonthLocator(bymonth=(1, 4, 7, 10)))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %Y"))
    _label(ax, y="Thousand PLN")
    return fig


# --- stage 6: live -------------------------------------------------------------------------------
def live_day(f: pd.DataFrame) -> plt.Figure:
    """Tomorrow: price forecast with intervals (top) and the committed battery schedule."""
    t = f["ts_utc"].dt.tz_convert("Europe/Warsaw").dt.tz_localize(None)
    fig, (ax, bx) = plt.subplots(
        2, 1, figsize=(9, 6), sharex=True, gridspec_kw={"height_ratios": [2, 1], "hspace": 0.35}
    )
    for (lo, hi), color, label in [
        (("q05", "q95"), "#cce3fd", "90% interval"),
        (("q25", "q75"), "#338ced", "50% interval"),
    ]:
        ax.fill_between(t, f[lo], f[hi], color=color, lw=0, step="post", label=label)
    ax.plot(t, f["forecast"], color=INK, lw=1.6, drawstyle="steps-post", label="Forecast (median)")
    ax.plot(t, f["naive_d1"], color=ORANGE, lw=1.2, drawstyle="steps-post", label="Yesterday")
    ax.legend(loc="upper left", ncol=4, frameon=False, fontsize=8.5)
    _style(ax, f"Forecast for {f.attrs['day']:%A %d %B %Y}", "Day-ahead price, PLN/MWh")
    net = f["battery_discharge_mw"] - f["battery_charge_mw"]
    bx.bar(t, net, width=1 / 96, align="edge", color=np.where(net >= 0, BLUE, ORANGE))
    bx.axhline(0, color=BASE, lw=0.8)
    _style(bx, "Battery schedule", "MW, positive = selling, negative = buying")
    bx.xaxis.set_major_locator(mdates.HourLocator(byhour=range(0, 24, 3)))
    bx.xaxis.set_major_formatter(mdates.DateFormatter("%H:%M"))
    return fig


def live_track_record(r: pd.DataFrame) -> plt.Figure:
    """Cumulative live battery profit: model vs naive vs perfect foresight."""
    fig, ax = plt.subplots(figsize=(9, 4.2))
    for col, color, label in [
        ("profit_perfect", BASE, "Perfect foresight"),
        ("profit_battery", BLUE, "Model (scenarios)"),
        ("profit_naive_battery", ORANGE, "Naive (D-1)"),
    ]:
        ax.plot(r["day"], r[col].cumsum() / 1000, color=color, lw=2, marker="o", ms=3, label=label)
    ax.legend(loc="upper left", frameon=False, fontsize=9)
    _style(ax, "Live track record", "Cumulative profit of a 1 MW / 2 MWh battery, thousand PLN")
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%d %b"))
    _label(ax, y="Thousand PLN")
    return fig
