"""Local storage: one Parquet file per source and month, queried with DuckDB.

Layout: ``data/raw/<source>/<YYYY-MM>.parquet``. Monthly files make re-runs incremental:
finished months are downloaded once, only the current month is refreshed.
"""

from __future__ import annotations

import os
from datetime import date
from pathlib import Path

import duckdb
import pandas as pd

DATA_DIR = Path(os.environ.get("EPF_DATA_DIR", Path(__file__).resolve().parents[3] / "data"))
RAW_DIR = DATA_DIR / "raw"


def month_path(source: str, month: date, root: Path | None = None) -> Path:
    return (root or RAW_DIR) / source / f"{month:%Y-%m}.parquet"


def save_month(df: pd.DataFrame, source: str, month: date, root: Path | None = None) -> Path:
    path = month_path(source, month, root)
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_parquet(path, index=False)
    return path


def load(source: str, root: Path | None = None) -> pd.DataFrame:
    """All months of one source as a single frame, sorted by time."""
    files = sorted(((root or RAW_DIR) / source).glob("*.parquet"))
    if not files:
        raise FileNotFoundError(f"No data for {source!r}; run `uv run epf download` first.")
    df = pd.concat((pd.read_parquet(f) for f in files), ignore_index=True)
    keys = ["ts_utc", "location"] if "location" in df.columns else ["ts_utc"]
    return df.drop_duplicates(keys, keep="last").sort_values(keys).reset_index(drop=True)


def connect(root: Path | None = None) -> duckdb.DuckDBPyConnection:
    """DuckDB connection with one view per downloaded source (e.g. ``SELECT * FROM pse_price``)."""
    root = root or RAW_DIR
    con = duckdb.connect()
    if root.exists():
        for src in sorted(p for p in root.iterdir() if p.is_dir() and any(p.glob("*.parquet"))):
            pattern = (src / "*.parquet").as_posix()
            con.execute(f"CREATE VIEW {src.name} AS SELECT * FROM read_parquet('{pattern}')")
    return con
