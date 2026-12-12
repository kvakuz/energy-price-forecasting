# Live paper trading

Every morning before the day-ahead gate closure (12:00 Warsaw time) a GitHub Actions job
downloads the latest data, forecasts tomorrow's 15-minute prices with calibrated
LightGBM quantiles and commits a schedule for a 1 MW / 2 MWh battery. Once the prices
are published, the forecast and the schedule are scored here. Nothing is edited
afterwards: the git history of this branch is the audit trail.

## Latest forecast: Sunday 13 December 2026

Committed before 12 Dec 12:00 Warsaw time. File: [`forecasts/2026-12-13.csv`](forecasts/2026-12-13.csv)

![tomorrow](tomorrow.png)

## Track record

No scored days yet: the first forecast is scored the day after its delivery day.

