# Live paper trading

Every morning before the day-ahead gate closure (12:00 Warsaw time) a GitHub Actions job
downloads the latest data, forecasts tomorrow's 15-minute prices with calibrated
LightGBM quantiles and commits a schedule for a 1 MW / 2 MWh battery. Once the prices
are published, the forecast and the schedule are scored here. Nothing is edited
afterwards: the git history of this branch is the audit trail.

## Latest forecast: Wednesday 23 December 2026

Committed before 22 Dec 12:00 Warsaw time. File: [`forecasts/2026-12-23.csv`](forecasts/2026-12-23.csv)

![tomorrow](tomorrow.png)

## Track record: 11 days (13 Dec 2026 – 23 Dec 2026)

| | Model | Naive (D-1) |
|---|---|---|
| MAE, PLN/MWh | 172.8 | 285.3 |
| Battery profit, PLN | 10,363 | 5,135 |
| Share of perfect foresight | 62% | 31% |

Interval coverage: 80% → 96%, 90% → 98%.

![track record](track_record.png)

Last days:

| Day | MAE model | MAE naive | Profit | Naive profit | Perfect |
|---|---|---|---|---|---|
| 2026-12-23 | 83 | 124 | 57 | -8 | 581 |
| 2026-12-22 | 139 | 113 | 158 | -168 | 383 |
| 2026-12-21 | 243 | 156 | 184 | -10 | 790 |
| 2026-12-20 | 72 | 119 | 385 | 284 | 806 |
| 2026-12-19 | 104 | 181 | 339 | -90 | 815 |
| 2026-12-18 | 128 | 199 | 667 | 461 | 1058 |
| 2026-12-17 | 100 | 117 | 979 | 551 | 1332 |
| 2026-12-16 | 145 | 377 | 61 | -612 | 437 |
| 2026-12-15 | 197 | 780 | 2001 | 251 | 2925 |
| 2026-12-14 | 470 | 660 | 3972 | 3526 | 5372 |
| 2026-12-13 | 221 | 312 | 1559 | 950 | 2276 |
