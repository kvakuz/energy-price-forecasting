"""Command line entry point: ``uv run epf <command>``."""

from __future__ import annotations

import argparse
from datetime import date

import pandas as pd

from epf.data import quality, store
from epf.data.pipeline import SOURCES, download


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="epf", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    dl = sub.add_parser("download", help="download / update raw data into data/raw")
    dl.add_argument("--sources", nargs="+", choices=list(SOURCES), help="default: all")
    dl.add_argument("--start", type=date.fromisoformat, help="YYYY-MM-DD (default: full history)")
    dl.add_argument("--end", type=date.fromisoformat, help="YYYY-MM-DD (default: tomorrow)")
    dl.add_argument("--force", action="store_true", help="re-download finished months too")

    chk = sub.add_parser("check", help="print data quality reports")
    chk.add_argument("--sources", nargs="+", choices=list(SOURCES), help="default: all")

    bt = sub.add_parser("backtest", help="rolling-origin backtest of the benchmark models")
    bt.add_argument("--start", type=date.fromisoformat, help="first test day (default 2025-07-01)")
    bt.add_argument("--end", type=date.fromisoformat, help="last test day (default: latest)")
    bt.add_argument("--jobs", type=int, help="parallel processes (default: CPUs - 1)")
    bt.add_argument(
        "--models", nargs="+", help="default: all (naive_d1 naive_d7 naive_weekly lear lgbm)"
    )

    sub.add_parser("evaluate", help="error metrics and Diebold-Mariano tests of the backtest")

    sub.add_parser("battery", help="battery arbitrage backtest on the stored forecasts (PLN)")

    lv = sub.add_parser(
        "live", help="forecast tomorrow, commit a battery schedule, score past days"
    )
    lv.add_argument("--day", type=date.fromisoformat, help="delivery day (default: tomorrow)")
    lv.add_argument("--out", help="output directory (default: live/)")
    lv.add_argument("--jobs", type=int, default=1, help="parallel processes")
    lv.add_argument("--download", action="store_true", help="update PSE and weather data first")

    sub.add_parser("report", help="export result tables for the Quarto report (report/tables)")

    args = parser.parse_args(argv)
    if args.command == "download":
        download(args.sources, args.start, args.end, force=args.force)
    elif args.command == "check":
        for name in args.sources or list(SOURCES):
            try:
                print(quality.check(store.load(name), name))
            except FileNotFoundError as e:
                print(f"[MISS] {name}: {e}")
    elif args.command == "backtest":
        from epf.backtest import runner

        kw = {"n_jobs": args.jobs, "models": args.models}
        if args.start:
            kw["start"] = pd.Timestamp(args.start)
        if args.end:
            kw["end"] = pd.Timestamp(args.end)
        runner.run_all(**kw)
    elif args.command == "live":
        from pathlib import Path

        from epf import live

        if args.download:
            download(["pse_price", "pse_actuals", "weather_forecast"])
        kw = {"n_jobs": args.jobs}
        if args.out:
            kw["root"] = Path(args.out)
        live.run(pd.Timestamp(args.day) if args.day else None, **kw)
    elif args.command == "report":
        from epf import report

        for path in report.export().values():
            print(path)
    elif args.command == "battery":
        from epf.battery import backtest as bb

        r = bb.run()
        s = bb.summary(r)
        print(f"{s.attrs['n_days']} days, battery 1 MW / 2 MWh")
        print(s.round(1).to_string())
        pairs = [
            ("point:lgbm", "point:naive_d1"),
            ("point:lgbm", "point:lear"),
            ("stoch:lam=0", "point:lgbm"),
        ]
        print("\nProfit differences, PLN per MW per year (moving-block bootstrap):")
        print(bb.compare(r, pairs).round(3).to_string(index=False))
    elif args.command == "evaluate":
        from epf.backtest import metrics, runner
        from epf.backtest import probabilistic as pr

        res = runner.with_derived(runner.load_results())
        point = res[~res["model"].str.endswith(("_cqr", "_conformal"))]
        s = metrics.summary(point, reference="naive_d1")
        print(f"Point forecasts: {s.attrs['n_days']} days, {s.attrs['n_periods']} periods")
        print(s.round(3).to_string())
        print("\nDiebold-Mariano p-values (row more accurate than column):")
        print(metrics.dm_matrix(point).round(4).to_string())
        prob = res[res["model"].isin(["lgbm", "lgbm_cqr", "lear_conformal"])]
        if prob["model"].nunique() > 1:
            ps = pr.prob_summary(prob)
            print(f"\nProbabilistic forecasts: {ps.attrs['n_days']} days")
            print(ps.round(1).to_string())


if __name__ == "__main__":
    main()
