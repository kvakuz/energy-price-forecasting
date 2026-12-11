"""Point-in-time weather forecasts from Open-Meteo (no API key).

The "previous runs" API returns, for every target hour, the value forecast N days earlier
(``<variable>_previous_dayN``). With N = 2 the forecast was issued >= 48 h before the
target hour. The latest target hour of day D is D 23:00 UTC, so its forecast is from
D-2 23:00 at the latest, which is well before the D-1 12:00 gate closure. These features
are therefore safe to use for day-ahead forecasting. History starts around March 2024.
"""

from __future__ import annotations

from datetime import date

import pandas as pd

from epf.data.http import get_json

PREVIOUS_RUNS_URL = "https://previous-runs-api.open-meteo.com/v1/forecast"
LEAD_DAYS = 2
VARIABLES = ["temperature_2m", "wind_speed_100m", "shortwave_radiation", "cloud_cover"]

# A handful of points: wind (north / north-west coast), solar and demand (big cities).
LOCATIONS: dict[str, tuple[float, float]] = {
    "slupsk": (54.46, 17.03),  # Pomeranian wind farms
    "koszalin": (54.19, 16.17),
    "suwalki": (54.10, 22.93),
    "warszawa": (52.23, 21.01),
    "poznan": (52.41, 16.93),
    "wroclaw": (51.11, 17.03),
    "katowice": (50.26, 19.02),
    "lublin": (51.25, 22.57),
}


def parse_previous_runs(doc: dict | list, names: list[str], lead_days: int) -> pd.DataFrame:
    """API response (one dict per location) -> long frame [ts_utc, location, variable columns]."""
    docs = doc if isinstance(doc, list) else [doc]
    frames = []
    for name, d in zip(names, docs, strict=True):
        hourly = d["hourly"]
        df = pd.DataFrame({"ts_utc": pd.to_datetime(hourly["time"], utc=True)})
        df["location"] = name
        for var in VARIABLES:
            df[var] = pd.to_numeric(hourly.get(f"{var}_previous_day{lead_days}"), errors="coerce")
        frames.append(df)
    return pd.concat(frames, ignore_index=True)


def fetch_forecasts(
    start: date, end: date, lead_days: int = LEAD_DAYS, locations: dict | None = None
) -> pd.DataFrame:
    """Forecasts issued ``lead_days`` before each target hour, for all locations."""
    locations = locations or LOCATIONS
    names = list(locations)
    params = {
        "latitude": ",".join(f"{lat}" for lat, _ in locations.values()),
        "longitude": ",".join(f"{lon}" for _, lon in locations.values()),
        "hourly": ",".join(f"{v}_previous_day{lead_days}" for v in VARIABLES),
        "start_date": f"{start}",
        "end_date": f"{end}",
        "timezone": "GMT",
    }
    df = parse_previous_runs(get_json(PREVIOUS_RUNS_URL, params), names, lead_days)
    df["lead_days"] = lead_days
    return df
