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

    sub.add_parser("evaluate", help="error metrics and Diebold-Mariano tests of the backtest")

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

        kw = {"n_jobs": args.jobs}
        if args.start:
            kw["start"] = pd.Timestamp(args.start)
        if args.end:
            kw["end"] = pd.Timestamp(args.end)
        runner.run_all(**kw)
    elif args.command == "evaluate":
        from epf.backtest import metrics, runner

        res = runner.load_results()
        s = metrics.summary(res, reference="naive_d1")
        print(f"{s.attrs['n_days']} days, {s.attrs['n_periods']} periods")
        print(s.round(3).to_string())
        print("\nDiebold-Mariano p-values (row more accurate than column):")
        print(metrics.dm_matrix(res).round(4).to_string())


if __name__ == "__main__":
    main()
