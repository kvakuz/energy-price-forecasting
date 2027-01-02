# Live paper trading

Every morning before the day-ahead gate closure (12:00 Warsaw time) a GitHub Actions job
downloads the latest data, forecasts tomorrow's 15-minute prices with calibrated
LightGBM quantiles and commits a schedule for a 1 MW / 2 MWh battery. Once the prices
are published, the forecast and the schedule are scored here. Nothing is edited
afterwards: the git history of this branch is the audit trail.

## Latest forecast: Sunday 03 January 2027

Committed before 02 Jan 12:00 Warsaw time. File: [`forecasts/2027-01-03.csv`](forecasts/2027-01-03.csv)

![tomorrow](tomorrow.png)

## Track record: 21 days (13 Dec 2026 – 03 Jan 2027)

| | Model | Naive (D-1) |
|---|---|---|
| MAE, PLN/MWh | 147.0 | 241.4 |
| Battery profit, PLN | 12,164 | 4,406 |
| Share of perfect foresight | 56% | 20% |

Interval coverage: 80% → 91%, 90% → 97%.

![track record](track_record.png)

Last days:

| Day | MAE model | MAE naive | Profit | Naive profit | Perfect |
|---|---|---|---|---|---|
| 2027-01-03 | 223 | 215 | 99 | -177 | 238 |
| 2027-01-02 | 155 | 237 | 200 | -228 | 402 |
| 2026-12-31 | 31 | 90 | 68 | -104 | 255 |
| 2026-12-30 | 100 | 139 | 361 | -1 | 626 |
| 2026-12-29 | 91 | 129 | 506 | 499 | 643 |
| 2026-12-28 | 74 | 225 | 356 | -695 | 831 |
| 2026-12-27 | 192 | 233 | 232 | -354 | 698 |
| 2026-12-26 | 144 | 212 | 235 | 83 | 399 |
| 2026-12-25 | 65 | 155 | -295 | 109 | 173 |
| 2026-12-24 | 112 | 296 | 38 | 139 | 724 |
| 2026-12-23 | 83 | 124 | 57 | -8 | 581 |
| 2026-12-22 | 139 | 113 | 158 | -168 | 383 |
| 2026-12-21 | 243 | 156 | 184 | -10 | 790 |
| 2026-12-20 | 72 | 119 | 385 | 284 | 806 |
