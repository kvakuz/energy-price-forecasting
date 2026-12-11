"""Download all sources month by month into ``data/raw`` (incremental)."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path

import pandas as pd

from epf.data import energy_charts, pse, weather
from epf.data.store import month_path, save_month


@dataclass(frozen=True)
class Source:
    name: str
    history_start: date
    fetch: Callable[[date, date], pd.DataFrame]


SOURCES: dict[str, Source] = {
    s.name: s
    for s in [
        Source("energy_charts_price", date(2016, 1, 1), energy_charts.fetch_prices),
        Source("pse_price", pse.HISTORY_START, lambda a, b: pse.fetch("pse_price", a, b)),
        Source("pse_actuals", pse.HISTORY_START, lambda a, b: pse.fetch("pse_actuals", a, b)),
        Source("pse_load", pse.HISTORY_START, lambda a, b: pse.fetch("pse_load", a, b)),
        Source("weather_forecast", date(2024, 3, 1), weather.fetch_forecasts),
    ]
}


def months(start: date, end: date) -> list[date]:
    """First day of every month touching [start, end]."""
    out, cur = [], start.replace(day=1)
    while cur <= end:
        out.append(cur)
        cur = (cur + timedelta(days=32)).replace(day=1)
    return out


def download(
    names: list[str] | None = None,
    start: date | None = None,
    end: date | None = None,
    *,
    force: bool = False,
    root: Path | None = None,
    log: Callable[[str], None] = print,
) -> None:
    """Fetch each source month by month; finished months that exist on disk are skipped.

    ``end`` defaults to tomorrow, because the day-ahead price for tomorrow is published today.
    """
    end = end or date.today() + timedelta(days=1)
    for name in names or list(SOURCES):
        src = SOURCES[name]
        first = max(start or src.history_start, src.history_start)
        for month in months(first, end):
            month_end = (month + timedelta(days=32)).replace(day=1) - timedelta(days=1)
            finished = month_end < date.today() - timedelta(days=3)
            if finished and not force and month_path(name, month, root).exists():
                continue
            a, b = max(month, first), min(month_end, end)
            df = src.fetch(a, b)
            save_month(df, name, month, root)
            log(f"{name:<22} {month:%Y-%m}  {len(df):>6} rows")
