from datetime import date

import pandas as pd
import pytest

from epf.data import pse


def row(dtime_utc, period_utc, value, pub="2025-11-19 12:48:12.657"):
    return {
        "dtime_utc": dtime_utc,
        "period_utc": period_utc,
        "csdac_pln": value,
        "publication_ts_utc": pub,
    }


@pytest.mark.parametrize(
    ("label", "minutes"),
    [("22:00 - 22:15", 15), ("23:45 - 24:00", 15), ("00 - 01", 60), ("23 - 24", 60)],
)
def test_period_minutes(label, minutes):
    assert pse._period_minutes(label) == minutes


def test_to_frame_converts_period_end_to_start_utc():
    rows = [
        row("2025-11-19 23:15:00", "23:00 - 23:15", 454.19),
        row("2025-11-19 23:30", "23:15 - 23:30", 454.15),  # API mixes timestamp formats
    ]
    df = pse.to_frame(rows, {"csdac_pln": "price_pln_mwh"})
    assert list(df.columns) == ["ts_utc", "price_pln_mwh", "publication_ts_utc"]
    assert df["ts_utc"].iloc[0] == pd.Timestamp("2025-11-19 23:00", tz="UTC")
    assert df["ts_utc"].iloc[1] == pd.Timestamp("2025-11-19 23:15", tz="UTC")
    assert df["price_pln_mwh"].tolist() == [454.19, 454.15]


def test_to_frame_keeps_latest_publication_for_corrected_rows():
    rows = [
        row("2025-11-19 23:15:00", "23:00 - 23:15", 100.0, pub="2025-11-19 12:00:00"),
        row("2025-11-19 23:15:00", "23:00 - 23:15", 101.0, pub="2025-11-19 15:00:00"),
    ]
    df = pse.to_frame(rows, {"csdac_pln": "price_pln_mwh"})
    assert df["price_pln_mwh"].tolist() == [101.0]


def test_to_frame_empty():
    assert pse.to_frame([], {"csdac_pln": "price_pln_mwh"}).empty


def test_fetch_raw_follows_next_link(monkeypatch):
    pages = {
        f"{pse.BASE_URL}/csdac-pln": {"value": [1, 2], "nextLink": "https://next/page2"},
        "https://next/page2": {"value": [3]},
    }
    calls = []

    def fake_get_json(url, params=None):
        calls.append((url, params))
        return pages[url]

    monkeypatch.setattr(pse, "get_json", fake_get_json)
    assert pse.fetch_raw("csdac-pln", date(2025, 1, 1), date(2025, 1, 31)) == [1, 2, 3]
    assert "business_date ge '2025-01-01'" in calls[0][1]["$filter"]
    assert calls[1][1] is None  # the next link already carries the query


@pytest.mark.network
def test_live_price_one_day():
    df = pse.fetch("pse_price", date(2025, 11, 20), date(2025, 11, 20))
    assert len(df) == 96  # 15-minute periods
    # The day-ahead price is published on D-1 (after the 12:00 CET gate closure).
    assert (df["publication_ts_utc"] < pd.Timestamp("2025-11-20", tz="UTC")).all()
