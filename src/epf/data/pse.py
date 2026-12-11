"""PSE (Polish TSO) market data API: https://api.raporty.pse.pl (no API key).

The API is OData-like: ``$filter`` on ``business_date``, ``$select``, ``$first`` and a
``nextLink`` for paging (``$top`` is not supported). History starts on 2024-06-14.

Every row carries the period *end* time (``dtime_utc``) and a ``publication_ts_utc``.
We convert to the period *start* in UTC (``ts_utc``) and keep the publication time, which
is what makes point-in-time (no look-ahead) checks possible later on.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import pandas as pd

from epf.data.http import get_json

BASE_URL = "https://api.raporty.pse.pl/api"
HISTORY_START = date(2024, 6, 14)


@dataclass(frozen=True)
class PseDataset:
    """How to turn one PSE endpoint into a tidy table."""

    endpoint: str
    columns: dict[str, str]  # API field -> our column name
    description: str


DATASETS: dict[str, PseDataset] = {
    "pse_price": PseDataset(
        "csdac-pln",
        {"csdac_pln": "price_pln_mwh"},
        "Day-ahead (SDAC) market price for Poland, PLN/MWh. Published around 13:00-14:00 CET "
        "on D-1, i.e. after the 12:00 gate closure: this is the forecasting TARGET.",
    ),
    "pse_actuals": PseDataset(
        "his-wlk-cal",
        {"demand": "demand_mw", "wi": "wind_mw", "pv": "solar_mw"},
        "Actual demand and wind/solar generation, MW. Published after the fact: usable as "
        "features only with a lag (see epf.features).",
    ),
    "pse_load": PseDataset(
        "kse-load",
        {"load_actual": "load_actual_mw", "load_fcst": "load_fcst_mw"},
        "Actual system load (and PSE's latest load forecast), MW. Published after the fact.",
    ),
}


def _period_minutes(period: str) -> int:
    """Length of a PSE period label: '22:00 - 22:15' -> 15, '00 - 01' -> 60, '23:45 - 24:00'."""

    def to_min(s: str) -> int:
        s = s.strip()
        h, m = (s.split(":") + ["0"])[:2]
        return int(h) * 60 + int(m)

    start, end = period.split("-")
    return (to_min(end) - to_min(start)) % (24 * 60) or 24 * 60


def fetch_raw(endpoint: str, start: date, end: date, select: list[str] | None = None) -> list[dict]:
    """Download all rows with business_date in [start, end], following ``nextLink`` pages."""
    params: dict[str, str] | None = {
        "$filter": f"business_date ge '{start:%Y-%m-%d}' and business_date le '{end:%Y-%m-%d}'"
    }
    if select:
        params["$select"] = ",".join(select)
    url: str | None = f"{BASE_URL}/{endpoint}"
    rows: list[dict] = []
    while url:
        doc = get_json(url, params)
        rows.extend(doc.get("value", []))
        url, params = doc.get("nextLink"), None  # nextLink already contains the query
    return rows


def to_frame(rows: list[dict], columns: dict[str, str]) -> pd.DataFrame:
    """Rows from the API -> tidy frame indexed by period start (UTC)."""
    out_cols = ["ts_utc", *columns.values(), "publication_ts_utc"]
    if not rows:
        return pd.DataFrame(columns=out_cols)
    raw = pd.DataFrame(rows)
    end = pd.to_datetime(raw["dtime_utc"], format="mixed", utc=True)
    minutes = raw["period_utc"].map(_period_minutes)
    df = pd.DataFrame({"ts_utc": end - pd.to_timedelta(minutes, unit="min")})
    for api_col, col in columns.items():
        df[col] = pd.to_numeric(raw[api_col], errors="coerce")
    df["publication_ts_utc"] = pd.to_datetime(raw["publication_ts_utc"], format="mixed", utc=True)
    df = df.sort_values(["ts_utc", "publication_ts_utc"])
    # If the same period appears twice, keep the latest publication (a correction).
    return df.drop_duplicates("ts_utc", keep="last").reset_index(drop=True)[out_cols]


def fetch(name: str, start: date, end: date) -> pd.DataFrame:
    """Download one of :data:`DATASETS` for business dates [start, end]."""
    ds = DATASETS[name]
    select = ["dtime_utc", "period_utc", "publication_ts_utc", *ds.columns]
    return to_frame(fetch_raw(ds.endpoint, max(start, HISTORY_START), end, select), ds.columns)
