"""Market data service: provider fallback + cache + freshness.

Rules:
- Only COMPLETE bars are ever stored or returned (see sessions.is_complete), so the
  still-forming candle can never leak into a chart, an indicator or a replay.
- Per (provider, symbol, interval) the cache keeps one contiguous coverage range.
  A request fetches only the gaps: older than coverage, or newer than coverage.
- The newest edge is refreshed at most once per MIN_REFRESH_S.
- The whole range is re-pulled every FULL_REFRESH_S so split/dividend revisions of
  history are picked up (a revised bar older than that can be stale until then).
"""

from __future__ import annotations

import time
from collections.abc import Callable
from contextlib import closing
from dataclasses import dataclass

from marketmind.db import connect
from marketmind.marketdata import store
from marketmind.marketdata.models import (
    INTERVAL_SECONDS, Bar, DataUnavailable, UnsupportedRequest,
)
from marketmind.marketdata.provider import MarketDataProvider, configured_providers
from marketmind.marketdata.sessions import is_complete, latest_complete_start

MIN_REFRESH_S = 60
FULL_REFRESH_S = 7 * 86400


@dataclass
class Series:
    bars: list[Bar]
    provider: str
    tz: str
    currency: str | None
    fetched_at: int  # when the newest edge was last refreshed
    delay_seconds: int


class MarketData:
    def __init__(self, providers: list[MarketDataProvider] | None = None,
                 clock: Callable[[], float] = time.time):
        self.providers = providers if providers is not None else configured_providers()
        self.clock = clock

    def ensure(self, symbol: str, interval: str, start_ts: int,
               end_ts: int | None = None) -> tuple[store.Key, store.Coverage, int]:
        """Make sure [start_ts, end_ts] (default: latest) is cached. Returns (key, coverage, delay)."""
        if interval not in INTERVAL_SECONDS:
            raise UnsupportedRequest(f"Unsupported interval {interval!r}; use one of {', '.join(INTERVAL_SECONDS)}.")
        if symbol.endswith("=F"):  # near 24h sessions; the daily close model would expose forming bars
            raise UnsupportedRequest("Futures symbols are not supported: their sessions are not modelled.")
        errors: list[Exception] = []
        for p in self.providers:
            try:
                key, cov = self._ensure(p, symbol, interval, start_ts, end_ts)
                return key, cov, p.delay_seconds
            except (DataUnavailable, UnsupportedRequest) as exc:
                errors.append(exc)
        msg = "; ".join(str(e) for e in errors) or "no market data providers configured"
        if errors and all(isinstance(e, UnsupportedRequest) for e in errors):
            raise UnsupportedRequest(msg)
        raise DataUnavailable(msg)

    def bars(self, symbol: str, interval: str, start_ts: int, end_ts: int | None = None) -> Series:
        key, cov, delay = self.ensure(symbol, interval, start_ts, end_ts)
        hi = cov.to_ts if end_ts is None else min(end_ts, cov.to_ts)
        with closing(connect()) as conn:
            bars = store.read_bars(conn, key, start_ts, hi)
        return Series(bars, key[0], cov.tz, cov.currency, cov.fetched_at, delay)

    def _ensure(self, p: MarketDataProvider, symbol: str, interval: str,
                start_ts: int, end_ts: int | None) -> tuple[store.Key, store.Coverage]:
        if interval not in p.max_lookback_days:
            raise UnsupportedRequest(f"{p.name} does not provide {interval} bars.")
        now = int(self.clock())
        limit = p.max_lookback_days[interval]
        if limit is not None and start_ts < now - limit * 86400:
            raise UnsupportedRequest(f"{p.name} serves {interval} bars only for the last {limit} days.")

        key: store.Key = (p.name, symbol, interval)
        want = now if end_ts is None else end_ts
        with closing(connect()) as conn:
            cov = store.get_coverage(conn, key)

            def pull(lo: int, hi: int) -> tuple[list[Bar], str, str | None]:
                res = p.fetch(symbol, interval, lo, hi)
                tz = cov.tz if cov else res.exchange_tz
                bars = [b for b in res.bars
                        if tz and is_complete(b.ts, interval, tz, now, p.delay_seconds)]
                # yfinance reports a network failure as an empty frame, so "nothing" never counts
                # as coverage. Every gap fetch overlaps a cached bar, so success is never empty.
                if not tz or not bars:
                    raise DataUnavailable(f"{p.name} returned no data for {symbol} ({interval}).")
                return bars, tz, res.currency

            if cov is None or now - cov.full_at > FULL_REFRESH_S:
                # Cold cache or weekly re-pull. Fetch first: a failure leaves the old cache intact.
                lo, hi = start_ts, want
                if cov:
                    lo, hi = min(lo, cov.from_ts), max(hi, cov.to_ts)
                    if limit is not None:
                        lo = max(lo, now - limit * 86400)
                bars, tz, currency = pull(lo, hi)
                to = min(hi, latest_complete_start(now, interval, tz, p.delay_seconds))
                cov = store.Coverage(min(lo, to), to, tz, currency, now, now)
                store.replace(conn, key, bars, cov)
                return key, cov

            hi = min(want, latest_complete_start(now, interval, cov.tz, p.delay_seconds))
            if start_ts < cov.from_ts:
                first = store.first_ts_at_or_after(conn, key, cov.from_ts, cov.to_ts)
                store.upsert_bars(conn, key, pull(start_ts, cov.from_ts if first is None else first)[0])
                cov.from_ts = start_ts
            if hi > cov.to_ts and (end_ts is not None or now - cov.fetched_at >= MIN_REFRESH_S):
                last = store.last_bars(conn, key, cov.to_ts, 1)
                store.upsert_bars(conn, key, pull(last[0].ts if last else cov.to_ts, hi)[0])
                cov.to_ts, cov.fetched_at = hi, now
            store.put_coverage(conn, key, cov)
        return key, cov
