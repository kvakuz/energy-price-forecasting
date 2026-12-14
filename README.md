# Live paper trading

Every morning before the day-ahead gate closure (12:00 Warsaw time) a GitHub Actions job
downloads the latest data, forecasts tomorrow's 15-minute prices with calibrated
LightGBM quantiles and commits a schedule for a 1 MW / 2 MWh battery. Once the prices
are published, the forecast and the schedule are scored here. Nothing is edited
afterwards: the git history of this branch is the audit trail.

## Latest forecast: Tuesday 15 December 2026

Committed before 14 Dec 12:00 Warsaw time. File: [`forecasts/2026-12-15.csv`](forecasts/2026-12-15.csv)

![tomorrow](tomorrow.png)

## Track record: 2 days (13 Dec 2026 – 14 Dec 2026)

| | Model | Naive (D-1) |
|---|---|---|
| MAE, PLN/MWh | 345.2 | 486.0 |
| Battery profit, PLN | 5,532 | 4,476 |
| Share of perfect foresight | 72% | 59% |

Interval coverage: 80% → 86%, 90% → 89%.

![track record](track_record.png)

Last days:

| Day | MAE model | MAE naive | Profit | Naive profit | Perfect |
|---|---|---|---|---|---|
| 2026-12-14 | 470 | 660 | 3972 | 3526 | 5372 |
| 2026-12-13 | 221 | 312 | 1559 | 950 | 2276 |
