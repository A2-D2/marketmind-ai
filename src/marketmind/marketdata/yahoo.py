"""Yahoo Finance (yfinance) provider: free, unofficial, ~15 min delayed intraday."""

from __future__ import annotations

import math
from datetime import datetime, timezone
from typing import cast

import pandas as pd
import yfinance as yf

from marketmind.marketdata.models import Bar, DataUnavailable, FetchResult

DAY = 86400


class YahooProvider:
    name = "yahoo"
    delay_seconds = 20 * 60  # feed lags ~15 min; small margin so a bar is not frozen half-formed
    # Yahoo caps intraday history (5m/15m: 60 days, 1h: 730 days); stay inside the caps.
    max_lookback_days = {"5m": 55, "15m": 55, "1h": 700, "1d": None}

    def fetch(self, symbol: str, interval: str, start_ts: int, end_ts: int) -> FetchResult:
        ticker = yf.Ticker(symbol)
        # Pad both edges by a day: yfinance treats start/end as dates in the exchange tz.
        start = datetime.fromtimestamp(start_ts - DAY, timezone.utc)
        end = datetime.fromtimestamp(end_ts + 2 * DAY, timezone.utc)
        try:
            df = ticker.history(start=start, end=end, interval=interval,
                                auto_adjust=False, prepost=False, actions=False)
        except Exception as exc:  # network, rate limit, unknown symbol
            raise DataUnavailable(f"yfinance error for {symbol}: {exc}") from exc

        tz = currency = None
        try:
            meta = ticker.history_metadata or {}
            tz, currency = meta.get("exchangeTimezoneName"), meta.get("currency")
        except Exception:  # metadata is optional; the index timezone is the fallback
            pass
        if df is None or df.empty:
            return FetchResult([], tz, currency)

        index = cast("pd.DatetimeIndex", df.index)  # tz-aware in the exchange timezone
        tz = tz or (str(index.tz) if index.tz is not None else None)
        o, h, low, c, v = (df[col].to_numpy(dtype=float) for col in ("Open", "High", "Low", "Close", "Volume"))
        bars = [
            Bar(int(stamp.timestamp()), round(o[i], 4), round(h[i], 4), round(low[i], 4), round(c[i], 4),
                0 if math.isnan(v[i]) else int(v[i]))
            for i, stamp in enumerate(index)
            if not any(math.isnan(x[i]) for x in (o, h, low, c))
        ]
        return FetchResult(bars, tz, currency)
