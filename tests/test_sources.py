from datetime import date

import pandas as pd
import pytest

from epf.data import energy_charts, weather


def test_parse_energy_charts_prices():
    doc = {"unix_seconds": [1559340000, 1559343600, 1559343600], "price": [46.8, None, 46.0]}
    df = energy_charts.parse_prices(doc)
    assert df["ts_utc"].iloc[0] == pd.Timestamp("2019-05-31 22:00", tz="UTC")
    assert df["price_eur_mwh"].tolist() == [46.8, 46.0]  # null dropped, duplicate removed


def test_energy_charts_fetch_is_chunked(monkeypatch):
    seen = []

    def fake_get_json(url, params):
        seen.append((params["start"], params["end"]))
        return {"unix_seconds": [], "price": []}

    monkeypatch.setattr(energy_charts, "get_json", fake_get_json)
    energy_charts.fetch_prices(date(2020, 1, 1), date(2020, 12, 31), chunk_days=100)
    assert seen[0] == ("2020-01-01", "2020-04-09")
    assert seen[-1][1] == "2020-12-31"
    assert len(seen) == 4


def test_parse_previous_runs_multi_location():
    def loc(v):
        return {
            "hourly": {
                "time": ["2025-01-01T00:00", "2025-01-01T01:00"],
                **{f"{var}_previous_day2": [v, v + 1] for var in weather.VARIABLES},
            }
        }

    df = weather.parse_previous_runs([loc(1.0), loc(5.0)], ["a", "b"], lead_days=2)
    assert len(df) == 4
    assert df.loc[df["location"] == "b", "wind_speed_100m"].tolist() == [5.0, 6.0]
    assert df["ts_utc"].iloc[0] == pd.Timestamp("2025-01-01 00:00", tz="UTC")


@pytest.mark.parametrize("hour", range(24))
def test_weather_lead_time_is_before_gate_closure(hour):
    """Point-in-time guarantee: a forecast made LEAD_DAYS before any hour of day D was
    issued before the day-ahead gate closure (D-1 12:00 CET = 11:00 UTC in winter)."""
    target = pd.Timestamp("2025-01-15", tz="UTC") + pd.Timedelta(hours=hour)
    issued = target - pd.Timedelta(days=weather.LEAD_DAYS)
    gate_closure = pd.Timestamp("2025-01-14 11:00", tz="UTC")
    assert issued < gate_closure


@pytest.mark.network
def test_live_energy_charts_and_weather():
    prices = energy_charts.fetch_prices(date(2019, 6, 1), date(2019, 6, 1))
    assert len(prices) == 24
    wx = weather.fetch_forecasts(date(2025, 6, 1), date(2025, 6, 1))
    assert set(wx["location"]) == set(weather.LOCATIONS)
    assert wx["wind_speed_100m"].notna().all()
