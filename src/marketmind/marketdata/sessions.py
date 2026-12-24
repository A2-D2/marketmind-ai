"""Timestamps, exchange sessions and bar completeness.

All stored times are UTC epoch seconds. Exchange-local time is used only to decide
which session a daily bar belongs to and when it is complete.

Known simplification: regular hours/close are modelled for America/New_York only.
Other exchanges are treated conservatively: a daily bar counts as complete only after
local midnight, so a bar that may still be forming is never shown or replayed.
Holidays and early closes are not modelled.
"""

from __future__ import annotations

from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from marketmind.marketdata.models import INTERVAL_SECONDS

_OPEN = {"America/New_York": time(9, 30)}
_CLOSE = {"America/New_York": time(16, 0)}


def session_date(ts: int, tz: str) -> date:
    return datetime.fromtimestamp(ts, ZoneInfo(tz)).date()


def day_start_ts(d: date, tz: str) -> int:
    """UTC epoch of local midnight on `d` in the exchange timezone."""
    return int(datetime.combine(d, time(0), ZoneInfo(tz)).timestamp())


def _close_ts(d: date, tz: str) -> int:
    close = _CLOSE.get(tz)
    if close is not None:
        return int(datetime.combine(d, close, ZoneInfo(tz)).timestamp())
    return day_start_ts(d + timedelta(days=1), tz)  # conservative


def bar_end(ts: int, interval: str, tz: str) -> int:
    if interval == "1d":
        return _close_ts(session_date(ts, tz), tz)
    return ts + INTERVAL_SECONDS[interval]


def is_complete(ts: int, interval: str, tz: str, now: int, delay: int) -> bool:
    """True once the bar has closed AND the provider's feed delay has passed."""
    return bar_end(ts, interval, tz) + delay <= now


def latest_complete_start(now: int, interval: str, tz: str, delay: int) -> int:
    """Start ts of the newest bar that `is_complete` would accept at `now`.

    Everything at or before this ts is final, so it is the upper edge of cache coverage.
    """
    t = now - delay
    if interval == "1d":
        d = session_date(t, tz)
        if t < _close_ts(d, tz):
            d -= timedelta(days=1)
        return day_start_ts(d, tz)
    # Exact bound (bars need not align to epoch boundaries, e.g. 1h bars start at 09:30).
    return t - INTERVAL_SECONDS[interval]


def is_regular_hours(now: int, tz: str) -> bool | None:
    """Weekday regular-session check (None for exchanges we do not model)."""
    if tz not in _OPEN:
        return None
    local = datetime.fromtimestamp(now, ZoneInfo(tz))
    return local.weekday() < 5 and _OPEN[tz] <= local.time() < _CLOSE[tz]
