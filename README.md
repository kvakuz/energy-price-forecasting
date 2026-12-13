# Live paper trading

Every morning before the day-ahead gate closure (12:00 Warsaw time) a GitHub Actions job
downloads the latest data, forecasts tomorrow's 15-minute prices with calibrated
LightGBM quantiles and commits a schedule for a 1 MW / 2 MWh battery. Once the prices
are published, the forecast and the schedule are scored here. Nothing is edited
afterwards: the git history of this branch is the audit trail.

## Latest forecast: Monday 14 December 2026

Committed before 13 Dec 12:00 Warsaw time. File: [`forecasts/2026-12-14.csv`](forecasts/2026-12-14.csv)

![tomorrow](tomorrow.png)

## Track record: 1 day (13 Dec 2026 – 13 Dec 2026)

| | Model | Naive (D-1) |
|---|---|---|
| MAE, PLN/MWh | 220.9 | 311.7 |
| Battery profit, PLN | 1,559 | 950 |
| Share of perfect foresight | 68% | 42% |

Interval coverage: 80% → 97%, 90% → 100%.

![track record](track_record.png)

Last days:

| Day | MAE model | MAE naive | Profit | Naive profit | Perfect |
|---|---|---|---|---|---|
| 2026-12-13 | 221 | 312 | 1559 | 950 | 2276 |
