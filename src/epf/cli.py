"""Command line entry point: ``uv run epf <command>``."""

from __future__ import annotations

import argparse
from datetime import date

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

    args = parser.parse_args(argv)
    if args.command == "download":
        download(args.sources, args.start, args.end, force=args.force)
    elif args.command == "check":
        for name in args.sources or list(SOURCES):
            try:
                print(quality.check(store.load(name), name))
            except FileNotFoundError as e:
                print(f"[MISS] {name}: {e}")


if __name__ == "__main__":
    main()
