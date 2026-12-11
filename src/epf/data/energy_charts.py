"""Energy-Charts API (Fraunhofer ISE): https://api.energy-charts.info (no API key).

Used for the *long* day-ahead price history for Poland (2016+, EUR/MWh). Prices are
licensed CC BY 4.0 (Bundesnetzagentur | SMARD.de), which must be credited when shown.
"""

from __future__ import annotations

from datetime import date, timedelta

import pandas as pd

from epf.data.http import get_json

BASE_URL = "https://api.energy-charts.info"
LICENSE = "CC BY 4.0, Bundesnetzagentur | SMARD.de (via Energy-Charts)"


def parse_prices(doc: dict) -> pd.DataFrame:
    """API response -> frame with period start (UTC) and price in EUR/MWh."""
    ts = pd.to_datetime(doc.get("unix_seconds", []), unit="s", utc=True)
    df = pd.DataFrame({"ts_utc": ts, "price_eur_mwh": pd.to_numeric(doc.get("price", []))})
    return df.dropna().drop_duplicates("ts_utc").sort_values("ts_utc").reset_index(drop=True)


def fetch_prices(start: date, end: date, bzn: str = "PL", chunk_days: int = 92) -> pd.DataFrame:
    """Day-ahead prices for a bidding zone between start and end (inclusive), in chunks."""
    parts = []
    cur = start
    while cur <= end:
        stop = min(cur + timedelta(days=chunk_days - 1), end)
        doc = get_json(f"{BASE_URL}/price", {"bzn": bzn, "start": f"{cur}", "end": f"{stop}"})
        parts.append(parse_prices(doc))
        cur = stop + timedelta(days=1)
    df = pd.concat(parts, ignore_index=True) if parts else parse_prices({})
    return df.drop_duplicates("ts_utc").reset_index(drop=True)
