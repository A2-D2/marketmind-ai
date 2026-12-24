"""Historical replay with a server-enforced cursor.

Guarantee: no code path outside `Replay.create` can read a bar newer than the session
cursor, and `create` only hands out the slice up to the cursor.
- The full series is never kept in memory or in a session; the session row stores the
  cursor, and every SQL read is bounded by `ts <= cursor_ts` (or, for `step`, returns
  the next n bars and moves the cursor to the last of them).
- No endpoint accepts a client-supplied cursor.
- Indicators and any future agent tool receive a `ReplayView`, which holds only revealed
  bars, has no reference to the session or the store, and cannot step.

A replayed bar is revealed when it is COMPLETE; the cursor bar is the latest one the
learner can see (for daily bars: that day's close is known).
"""

from __future__ import annotations

import uuid
from contextlib import closing
from dataclasses import dataclass
from datetime import date, datetime, timezone

from marketmind.db import connect
from marketmind.marketdata import store
from marketmind.marketdata.indicators import INDICATORS
from marketmind.marketdata.models import Bar, UnsupportedRequest
from marketmind.marketdata.service import MarketData
from marketmind.marketdata.sessions import day_start_ts

CONTEXT_BARS = 300
# Calendar days of history to pull before the start date so ~CONTEXT_BARS bars are visible.
CONTEXT_DAYS = {"1d": 500, "1h": 60, "15m": 15, "5m": 6}
MAX_STEP = 50
SESSION_TTL_S = 7 * 86400


class SessionGone(LookupError):
    """Session unknown, or its cached bars were cleared."""


@dataclass(frozen=True)
class ReplayView:
    """Read-only view of what the learner has seen so far. Safe to hand to agents."""

    symbol: str
    interval: str
    tz: str
    bars: tuple[Bar, ...]

    def closes(self) -> list[float]:
        return [b.close for b in self.bars]

    def indicator(self, kind: str, period: int) -> list[float | None]:
        if kind not in INDICATORS:
            raise UnsupportedRequest(f"Unknown indicator {kind!r}; use one of {', '.join(INDICATORS)}.")
        return INDICATORS[kind](self.closes(), period)


@dataclass(frozen=True)
class Snapshot:
    session_id: str
    view: ReplayView
    new_bars: tuple[Bar, ...]
    done: bool


class Replay:
    def __init__(self, md: MarketData):
        self.md = md

    def create(self, symbol: str, interval: str, start: date) -> Snapshot:
        now = int(self.md.clock())
        if interval not in CONTEXT_DAYS:
            raise UnsupportedRequest(f"Unsupported interval {interval!r}.")
        approx = int(datetime(start.year, start.month, start.day, tzinfo=timezone.utc).timestamp())
        key, cov, _ = self.md.ensure(symbol, interval, approx - CONTEXT_DAYS[interval] * 86400)

        with closing(connect()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")  # read bars and insert the session from one cache version
            self._purge_old(conn, now)
            cursor = store.first_ts_at_or_after(conn, key, day_start_ts(start, cov.tz), cov.to_ts)
            if cursor is None or not store.next_bars(conn, key, cursor, cov.to_ts, 1):
                raise UnsupportedRequest(f"No {interval} bars for {symbol} after {start}: pick an earlier start date.")
            visible = store.last_bars(conn, key, cursor, CONTEXT_BARS)
            sid = uuid.uuid4().hex[:16]
            conn.execute(
                "INSERT INTO replay_sessions (id, provider, symbol, interval, tz, context_from_ts, "
                "start_ts, cursor_ts, end_ts, created_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (sid, key[0], symbol, interval, cov.tz, visible[0].ts, cursor, cursor, cov.to_ts, now))
        view = ReplayView(symbol, interval, cov.tz, tuple(visible))
        return Snapshot(sid, view, view.bars, done=False)

    def step(self, session_id: str, n: int = 1) -> Snapshot:
        n = max(0, min(n, MAX_STEP))  # 0 re-reads the view without moving the cursor
        with closing(connect()) as conn, conn:
            conn.execute("BEGIN IMMEDIATE")  # one step at a time: no two requests read the same cursor
            s = conn.execute("SELECT * FROM replay_sessions WHERE id=?", (session_id,)).fetchone()
            if s is None:
                raise SessionGone("Replay session not found (it expired or its data was refreshed).")
            key: store.Key = (s["provider"], s["symbol"], s["interval"])
            if not store.read_bars(conn, key, s["cursor_ts"], s["cursor_ts"]):
                raise SessionGone("Cached bars for this replay changed; start a new replay.")
            ahead = store.next_bars(conn, key, s["cursor_ts"], s["end_ts"], n + 1)  # +1 tells us if more remain
            new = ahead[:n]
            cursor = new[-1].ts if new else s["cursor_ts"]
            if new:
                conn.execute("UPDATE replay_sessions SET cursor_ts=? WHERE id=?", (cursor, session_id))
            visible = store.read_bars(conn, key, s["context_from_ts"], cursor)
            done = len(ahead) <= n
        view = ReplayView(s["symbol"], s["interval"], s["tz"], tuple(visible))
        return Snapshot(session_id, view, tuple(new), done)

    @staticmethod
    def _purge_old(conn, now: int) -> None:
        conn.execute("DELETE FROM replay_sessions WHERE created_at < ?", (now - SESSION_TTL_S,))
