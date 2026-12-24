"""Deterministic fake market data provider + clock helpers for tests (no network)."""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from marketmind.marketdata.models import Bar, DataUnavailable, FetchResult

NY = ZoneInfo("America/New_York")


def ny(y, m, d, hh=0, mm=0) -> int:
    return int(datetime(y, m, d, hh, mm, tzinfo=NY).timestamp())


def _price(d: date) -> float:
    return 100.0 + (d.toordinal() % 17)


class FakeProvider:
    """Weekday bars. Like a real feed it also returns the still-forming bar and pads the range."""

    def __init__(self, name="fake", tz="America/New_York", fail=False):
        self.name, self.tz, self.fail = name, tz, fail
        self.delay_seconds = 20 * 60
        self.max_lookback_days = {"1d": None, "1h": 700, "5m": 55}
        self.calls: list[tuple[str, int, int]] = []

    def fetch(self, symbol, interval, start_ts, end_ts):
        self.calls.append((interval, start_ts, end_ts))
        if self.fail:
            raise DataUnavailable("boom")
        zone = ZoneInfo(self.tz)
        lo, hi = start_ts - 86400, end_ts + 2 * 86400
        d = datetime.fromtimestamp(lo, zone).date()
        last = datetime.fromtimestamp(hi, zone).date()
        bars: list[Bar] = []
        while d <= last:
            if d.weekday() < 5:
                p = _price(d)
                if interval == "1d":
                    starts = [int(datetime.combine(d, time(0), zone).timestamp())]
                else:
                    starts = [int(datetime.combine(d, time(9, 30), zone).timestamp()) + k * 3600 for k in range(7)]
                for i, ts in enumerate(starts):
                    if lo <= ts <= hi:
                        bars.append(Bar(ts, p, p + 1, p - 1, p + 0.5 + i * 0.01, 1000))
            d += timedelta(days=1)
        return FetchResult(bars, self.tz, "USD")
