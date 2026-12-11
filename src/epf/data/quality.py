"""Data quality checks: duplicates, gaps on the expected time grid, missing values.

All timestamps are UTC period starts, so daylight-saving changes cannot create
duplicate or missing hours: a DST day simply has 92 or 100 quarter-hours in local time.
"""

from __future__ import annotations

from dataclasses import dataclass

import pandas as pd


@dataclass
class QualityReport:
    source: str
    rows: int
    first: pd.Timestamp | None
    last: pd.Timestamp | None
    freq: pd.Timedelta | None
    duplicates: int
    missing_periods: int
    null_values: int

    @property
    def ok(self) -> bool:
        return self.duplicates == 0 and self.missing_periods == 0

    def __str__(self) -> str:
        status = "OK " if self.ok else "WARN"
        return (
            f"[{status}] {self.source:<22} rows={self.rows:>8}  {self.first} -> {self.last}  "
            f"freq={self.freq}  dup={self.duplicates}  missing={self.missing_periods}  "
            f"nulls={self.null_values}"
        )


def infer_freq(ts: pd.Series) -> pd.Timedelta | None:
    """Most common step between consecutive timestamps."""
    diffs = ts.drop_duplicates().sort_values().diff().dropna()
    return diffs.mode().iloc[0] if len(diffs) else None


def count_missing(ts: pd.Series) -> int:
    """Number of missing periods, judged against the *local* step size.

    The day-ahead market moved from hourly to 15-minute periods on 2025-10-01, so one
    series can contain both. A step is a gap if it is longer than both neighbouring steps
    (so the hourly -> 15-min switch itself is not reported as a gap).
    """
    steps = ts.drop_duplicates().sort_values().diff().dropna().reset_index(drop=True)
    if steps.empty:
        return 0
    local = pd.concat([steps.shift(1), steps.shift(-1)], axis=1).max(axis=1).fillna(steps)
    return int(sum(round(s / r) - 1 for s, r in zip(steps, local, strict=True) if s > r))


def check(df: pd.DataFrame, source: str) -> QualityReport:
    """Check one source. Multi-location tables are checked per location and summed."""
    if df.empty:
        return QualityReport(source, 0, None, None, None, 0, 0, 0)
    groups = [g for _, g in df.groupby("location")] if "location" in df.columns else [df]
    dup = missing = 0
    freq = None
    for g in groups:
        ts = g["ts_utc"]
        dup += int(ts.duplicated().sum())
        freq = infer_freq(ts)
        missing += count_missing(ts)
    values = df.drop(columns=[c for c in ("ts_utc", "location") if c in df.columns])
    return QualityReport(
        source=source,
        rows=len(df),
        first=df["ts_utc"].min(),
        last=df["ts_utc"].max(),
        freq=freq,
        duplicates=dup,
        missing_periods=missing,
        null_values=int(values.isna().sum().sum()),
    )
