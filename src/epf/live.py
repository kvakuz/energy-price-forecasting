"""Live paper trading: every morning before the gate closure, forecast tomorrow and commit a
battery schedule; later, score earlier forecasts against the published prices.

``uv run epf live`` (run daily by .github/workflows/live.yml) writes to ``live/``:

* ``forecasts/<day>.csv``: quarter-hour forecast for the delivery day (median, quantiles,
  naive benchmark) and the committed battery schedules;
* ``track_record.csv``: one row per scored delivery day;
* ``README.md`` and ``track_record.png``: the running scoreboard.

Nothing here can look ahead: all inputs pass through ``as_of``, which keeps only what was
public at the gate closure (D-1 12:00 local). Live this changes nothing, but it makes
``epf live --day <past day>`` an honest replay, which is how the pipeline is tested.
"""

from __future__ import annotations

import warnings
from collections.abc import Callable
from pathlib import Path

import numpy as np
import pandas as pd

from epf.backtest import engine
from epf.backtest import probabilistic as pr
from epf.battery import scenarios as sc
from epf.battery.lp import Battery, Schedule, optimise, profit
from epf.data import store
from epf.features.build import TARGET, build, gate_closure
from epf.models.gbm import QUANTILES, LGBMQuantile, qcol

TZ = "Europe/Warsaw"
LIVE_DIR = Path(__file__).resolve().parents[2] / "live"
CALIBRATION_DAYS = 84  # recent out-of-sample forecasts used for conformal calibration
BATTERY = Battery()
DT = 0.25


def tomorrow(now: pd.Timestamp | None = None) -> pd.Timestamp:
    now = pd.Timestamp.now(tz=TZ) if now is None else now.tz_convert(TZ)
    return now.tz_localize(None).normalize() + pd.Timedelta(days=1)


def day_periods(day: pd.Timestamp) -> pd.DatetimeIndex:
    """UTC start times of the 15-minute periods of a local delivery day (92/96/100)."""
    start = pd.Timestamp(day).tz_localize(TZ)
    end = (pd.Timestamp(day) + pd.Timedelta(days=1)).tz_localize(TZ)
    return pd.date_range(start, end, freq="15min", inclusive="left").tz_convert("UTC")


def _local_day(ts: pd.Series) -> pd.Series:
    return ts.dt.tz_convert(TZ).dt.tz_localize(None).dt.normalize()


def as_of(
    price: pd.DataFrame, actuals: pd.DataFrame, weather: pd.DataFrame, day: pd.Timestamp
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Inputs as they were known at the gate closure for delivery day ``day``.

    Prices up to D-1, PSE actuals up to D-2, weather forecasts (issued two days ahead) up to
    the end of D. Placeholder rows with an unknown price are added for day D."""
    day = pd.Timestamp(day)
    p = price[_local_day(price["ts_utc"]) < day]
    target = pd.DataFrame({"ts_utc": day_periods(day), "price_pln_mwh": np.nan})
    p = pd.concat([p[["ts_utc", "price_pln_mwh"]], target], ignore_index=True)
    a = actuals[_local_day(actuals["ts_utc"]) < day - pd.Timedelta(days=1)]
    w = weather[weather["ts_utc"] < day_periods(day + pd.Timedelta(days=1))[0]]
    return p, a, w


def _schedule_frame(prefix: str, s: Schedule) -> dict[str, np.ndarray]:
    return {
        f"{prefix}_charge_mw": s.charge,
        f"{prefix}_discharge_mw": s.discharge,
        f"{prefix}_soc_mwh": s.soc,
    }


def forecast(
    day: pd.Timestamp,
    inputs: tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame] | None = None,
    n_jobs: int = 1,
    log: Callable[[str], None] = print,
    model_params: dict | None = None,
) -> pd.DataFrame:
    """Quarter-hour forecast and battery schedules for delivery day ``day``."""
    day = pd.Timestamp(day)
    if inputs is None:
        inputs = (
            store.load("pse_price"),
            store.load("pse_actuals"),
            store.load("weather_forecast"),
        )
    data = build(*as_of(*inputs, day))
    if day not in set(data["day"]):
        raise RuntimeError(f"inputs for {day:%Y-%m-%d} are incomplete (data not published yet?)")

    # Recent out-of-sample forecasts (weekly refit, as in the backtest) for the calibration,
    # then the forecast for D itself from a model fitted on everything before D.
    cal_days = pd.date_range(day - pd.Timedelta(days=CALIBRATION_DAYS), day, freq="D")
    log(f"fitting LightGBM for {len(cal_days) - 1} calibration days and {day:%Y-%m-%d}")
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        res = engine.run(
            LGBMQuantile(**(model_params or {})),
            data,
            cal_days,
            refit_every=7,
            n_jobs=n_jobs,
            anchor=day,
        )
    res["model"] = "lgbm"
    cqr = pr.conformalize_quantiles(res, "lgbm")
    f = cqr[cqr["day"] == day].sort_values("ts_utc").reset_index(drop=True)
    if f.empty:
        raise RuntimeError("not enough calibration days for the conformal step")

    # Battery: risk-neutral scenarios (as in stage 5) and, for comparison, the naive forecast.
    naive = data.loc[data["day"] == day].sort_values("ts_utc")[f"{TARGET}_d1"].to_numpy()
    S = sc.scenarios(f, sc.pit_table(cqr), n=56)
    out = pd.DataFrame(
        {
            "ts_utc": f["ts_utc"],
            "forecast": f[qcol(0.5)],
            **{qcol(q): f[qcol(q)] for q in QUANTILES},
            "naive_d1": naive,
            **_schedule_frame("battery", optimise(S, BATTERY, DT)),
            **_schedule_frame("naive_battery", optimise(naive, BATTERY, DT)),
        }
    )
    out.attrs["day"] = day
    out.attrs["gate_closure_utc"] = gate_closure(day)
    return out


# --- files ------------------------------------------------------------------------------------
def forecast_path(day: pd.Timestamp, root: Path = LIVE_DIR) -> Path:
    return root / "forecasts" / f"{pd.Timestamp(day):%Y-%m-%d}.csv"


def save_forecast(f: pd.DataFrame, root: Path = LIVE_DIR) -> Path:
    path = forecast_path(f.attrs["day"], root)
    path.parent.mkdir(parents=True, exist_ok=True)
    g = f.copy()
    g.insert(1, "time_local", g["ts_utc"].dt.tz_convert(TZ).dt.strftime("%Y-%m-%d %H:%M"))
    g["ts_utc"] = g["ts_utc"].dt.strftime("%Y-%m-%dT%H:%M:%SZ")
    g.round(3).to_csv(path, index=False)
    return path


def load_forecast(path: Path) -> pd.DataFrame:
    f = pd.read_csv(path)
    f["ts_utc"] = pd.to_datetime(f["ts_utc"], utc=True)
    return f


# --- scoring ----------------------------------------------------------------------------------
RECORD_COLUMNS = [
    "day",
    "mae_model",
    "mae_naive",
    "pinball",
    "cover_80",
    "cover_90",
    "profit_battery",
    "profit_naive_battery",
    "profit_perfect",
]


def score_day(f: pd.DataFrame, actual: pd.DataFrame) -> dict | None:
    """Score one stored forecast against the published prices; None if not complete yet."""
    a = actual.set_index("ts_utc")["price_pln_mwh"].reindex(f["ts_utc"])
    if a.isna().any():
        return None
    y = a.to_numpy()
    Q = f[[qcol(q) for q in QUANTILES]].to_numpy()

    def sched(prefix):
        return Schedule(
            f[f"{prefix}_charge_mw"].to_numpy(),
            f[f"{prefix}_discharge_mw"].to_numpy(),
            f[f"{prefix}_soc_mwh"].to_numpy(),
        )

    return {
        "mae_model": float(np.mean(np.abs(y - f["forecast"]))),
        "mae_naive": float(np.mean(np.abs(y - f["naive_d1"]))),
        "pinball": float(pr.pinball(y, Q, QUANTILES).mean()),
        "cover_80": float(np.mean((y >= f[qcol(0.1)]) & (y <= f[qcol(0.9)]))),
        "cover_90": float(np.mean((y >= f[qcol(0.05)]) & (y <= f[qcol(0.95)]))),
        "profit_battery": profit(sched("battery"), y, BATTERY, DT),
        "profit_naive_battery": profit(sched("naive_battery"), y, BATTERY, DT),
        "profit_perfect": profit(optimise(y, BATTERY, DT), y, BATTERY, DT),
    }


def update_track_record(price: pd.DataFrame, root: Path = LIVE_DIR) -> pd.DataFrame:
    """Score every stored forecast whose prices are published and not yet in the record."""
    path = root / "track_record.csv"
    record = pd.read_csv(path) if path.exists() else pd.DataFrame(columns=RECORD_COLUMNS)
    done = set(record["day"].astype(str))
    rows = []
    for fp in sorted((root / "forecasts").glob("*.csv")):
        if fp.stem in done:
            continue
        s = score_day(load_forecast(fp), price)
        if s is not None:
            rows.append({"day": fp.stem, **s})
    if rows:
        record = pd.concat([record, pd.DataFrame(rows)], ignore_index=True)
        record = record.sort_values("day").reset_index(drop=True)
        root.mkdir(parents=True, exist_ok=True)
        record[RECORD_COLUMNS].round(3).to_csv(path, index=False)
    return record


# --- report -----------------------------------------------------------------------------------
def write_report(record: pd.DataFrame, latest: pd.DataFrame | None, root: Path = LIVE_DIR) -> Path:
    from epf import plots

    root.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Live paper trading",
        "",
        "Every morning before the day-ahead gate closure (12:00 Warsaw time) a GitHub Actions job",
        "downloads the latest data, forecasts tomorrow's 15-minute prices with calibrated",
        "LightGBM quantiles and commits a schedule for a 1 MW / 2 MWh battery. Once the prices",
        "are published, the forecast and the schedule are scored here. Nothing is edited",
        "afterwards: the git history of this branch is the audit trail.",
        "",
    ]
    if latest is not None:
        d = latest.attrs["day"]
        plots.save(plots.live_day(latest), "tomorrow", root)
        lines += [
            f"## Latest forecast: {d:%A %d %B %Y}",
            "",
            f"Committed before {latest.attrs['gate_closure_utc'].tz_convert(TZ):%d %b %H:%M} "
            f"Warsaw time. File: [`forecasts/{d:%Y-%m-%d}.csv`](forecasts/{d:%Y-%m-%d}.csv)",
            "",
            "![tomorrow](tomorrow.png)",
            "",
        ]
    if len(record):
        r = record.copy()
        r["day"] = pd.to_datetime(r["day"])
        plots.save(plots.live_track_record(r), "track_record", root)
        n = len(r)
        lines += [
            f"## Track record: {n} day{'s' * (n != 1)} "
            f"({r['day'].min():%d %b %Y} – {r['day'].max():%d %b %Y})",
            "",
            "| | Model | Naive (D-1) |",
            "|---|---|---|",
            f"| MAE, PLN/MWh | {r['mae_model'].mean():.1f} | {r['mae_naive'].mean():.1f} |",
            f"| Battery profit, PLN | {r['profit_battery'].sum():,.0f} | "
            f"{r['profit_naive_battery'].sum():,.0f} |",
            f"| Share of perfect foresight | "
            f"{100 * r['profit_battery'].sum() / r['profit_perfect'].sum():.0f}% | "
            f"{100 * r['profit_naive_battery'].sum() / r['profit_perfect'].sum():.0f}% |",
            "",
            f"Interval coverage: 80% → {100 * r['cover_80'].mean():.0f}%, "
            f"90% → {100 * r['cover_90'].mean():.0f}%.",
            "",
            "![track record](track_record.png)",
            "",
            "Last days:",
            "",
            "| Day | MAE model | MAE naive | Profit | Naive profit | Perfect |",
            "|---|---|---|---|---|---|",
        ]
        for _, x in r.tail(14).iloc[::-1].iterrows():
            lines.append(
                f"| {x['day']:%Y-%m-%d} | {x['mae_model']:.0f} | {x['mae_naive']:.0f} | "
                f"{x['profit_battery']:.0f} | {x['profit_naive_battery']:.0f} | "
                f"{x['profit_perfect']:.0f} |"
            )
    else:
        lines += [
            "## Track record",
            "",
            "No scored days yet: the first forecast is scored the day after its delivery day.",
            "",
        ]
    path = root / "README.md"
    path.write_text("\n".join(lines) + "\n")
    return path


def run(
    day: pd.Timestamp | None = None,
    root: Path = LIVE_DIR,
    n_jobs: int = 1,
    log: Callable[[str], None] = print,
) -> None:
    day = tomorrow() if day is None else pd.Timestamp(day)
    inputs = (store.load("pse_price"), store.load("pse_actuals"), store.load("weather_forecast"))
    f = forecast(day, inputs, n_jobs=n_jobs, log=log)
    log(f"saved {save_forecast(f, root)}")
    record = update_track_record(inputs[0], root)
    log(f"report {write_report(record, f, root)}")
