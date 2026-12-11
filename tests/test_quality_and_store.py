from datetime import date

import pandas as pd

from epf.data import pipeline, quality, store


def grid(start, periods, freq):
    return pd.Series(pd.date_range(start, periods=periods, freq=freq, tz="UTC"))


def test_no_gaps_on_clean_series():
    assert quality.count_missing(grid("2025-01-01", 96, "15min")) == 0


def test_detects_missing_quarter_hours():
    ts = grid("2025-01-01", 96, "15min").drop([10, 11, 50]).reset_index(drop=True)
    assert quality.count_missing(ts) == 3


def test_hourly_to_15min_switch_is_not_a_gap():
    ts = pd.concat([grid("2025-09-30", 24, "1h"), grid("2025-10-01", 96, "15min")])
    assert quality.count_missing(ts.reset_index(drop=True)) == 0


def test_dst_day_in_utc_has_no_gaps_or_duplicates():
    # 2025-03-30: clocks jump forward in Poland -> only 92 local quarter-hours, but in UTC
    # the grid is perfectly regular.
    local_day = pd.date_range("2025-03-30", "2025-03-31", freq="15min", tz="Europe/Warsaw")[:-1]
    assert len(local_day) == 92
    df = pd.DataFrame({"ts_utc": local_day.tz_convert("UTC"), "price": 1.0})
    report = quality.check(df, "x")
    assert report.ok and report.duplicates == 0


def test_check_counts_duplicates_and_nulls():
    df = pd.DataFrame({"ts_utc": grid("2025-01-01", 4, "1h"), "price": [1.0, None, 3.0, 4.0]})
    df = pd.concat([df, df.iloc[[0]]])
    report = quality.check(df, "x")
    assert report.duplicates == 1 and report.null_values == 1 and not report.ok


def test_months():
    assert pipeline.months(date(2024, 11, 20), date(2025, 2, 1)) == [
        date(2024, 11, 1),
        date(2024, 12, 1),
        date(2025, 1, 1),
        date(2025, 2, 1),
    ]


def test_download_is_incremental(tmp_path, monkeypatch):
    calls = []

    def fake_fetch(a, b):
        calls.append((a, b))
        return pd.DataFrame({"ts_utc": [pd.Timestamp(a, tz="UTC")], "v": [1.0]})

    monkeypatch.setitem(
        pipeline.SOURCES, "fake", pipeline.Source("fake", date(2020, 1, 1), fake_fetch)
    )
    kw = dict(start=date(2020, 1, 15), end=date(2020, 3, 10), root=tmp_path, log=lambda _: None)
    pipeline.download(["fake"], **kw)
    assert calls == [
        (date(2020, 1, 15), date(2020, 1, 31)),
        (date(2020, 2, 1), date(2020, 2, 29)),
        (date(2020, 3, 1), date(2020, 3, 10)),
    ]
    pipeline.download(["fake"], **kw)  # finished months exist -> nothing re-downloaded
    assert len(calls) == 3

    df = store.load("fake", root=tmp_path)
    assert len(df) == 3
    con = store.connect(root=tmp_path)
    assert con.execute("SELECT count(*) FROM fake").fetchone()[0] == 3
