# Live paper trading

Every morning before the day-ahead gate closure (12:00 Warsaw time) a GitHub Actions job
downloads the latest data, forecasts tomorrow's 15-minute prices with calibrated
LightGBM quantiles and commits a schedule for a 1 MW / 2 MWh battery. Once the prices
are published, the forecast and the schedule are scored here. Nothing is edited
afterwards: the git history of this branch is the audit trail.

## Latest forecast: Sunday 20 December 2026

Committed before 19 Dec 12:00 Warsaw time. File: [`forecasts/2026-12-20.csv`](forecasts/2026-12-20.csv)

![tomorrow](tomorrow.png)

## Track record: 7 days (13 Dec 2026 – 19 Dec 2026)

| | Model | Naive (D-1) |
|---|---|---|
| MAE, PLN/MWh | 194.8 | 375.1 |
| Battery profit, PLN | 9,578 | 5,036 |
| Share of perfect foresight | 67% | 35% |

Interval coverage: 80% → 94%, 90% → 96%.

![track record](track_record.png)

Last days:

| Day | MAE model | MAE naive | Profit | Naive profit | Perfect |
|---|---|---|---|---|---|
| 2026-12-19 | 104 | 181 | 339 | -90 | 815 |
| 2026-12-18 | 128 | 199 | 667 | 461 | 1058 |
| 2026-12-17 | 100 | 117 | 979 | 551 | 1332 |
| 2026-12-16 | 145 | 377 | 61 | -612 | 437 |
| 2026-12-15 | 197 | 780 | 2001 | 251 | 2925 |
| 2026-12-14 | 470 | 660 | 3972 | 3526 | 5372 |
| 2026-12-13 | 221 | 312 | 1559 | 950 | 2276 |
