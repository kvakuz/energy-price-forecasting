# Live paper trading

Every morning before the day-ahead gate closure (12:00 Warsaw time) a GitHub Actions job
downloads the latest data, forecasts tomorrow's 15-minute prices with calibrated
LightGBM quantiles and commits a schedule for a 1 MW / 2 MWh battery. Once the prices
are published, the forecast and the schedule are scored here. Nothing is edited
afterwards: the git history of this branch is the audit trail.

## Latest forecast: Wednesday 16 December 2026

Committed before 15 Dec 12:00 Warsaw time. File: [`forecasts/2026-12-16.csv`](forecasts/2026-12-16.csv)

![tomorrow](tomorrow.png)

## Track record: 3 days (13 Dec 2026 – 15 Dec 2026)

| | Model | Naive (D-1) |
|---|---|---|
| MAE, PLN/MWh | 295.7 | 584.0 |
| Battery profit, PLN | 7,532 | 4,726 |
| Share of perfect foresight | 71% | 45% |

Interval coverage: 80% → 89%, 90% → 92%.

![track record](track_record.png)

Last days:

| Day | MAE model | MAE naive | Profit | Naive profit | Perfect |
|---|---|---|---|---|---|
| 2026-12-15 | 197 | 780 | 2001 | 251 | 2925 |
| 2026-12-14 | 470 | 660 | 3972 | 3526 | 5372 |
| 2026-12-13 | 221 | 312 | 1559 | 950 | 2276 |
