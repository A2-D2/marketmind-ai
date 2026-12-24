"""SQLite bar cache. Plain functions over a connection; the key is (provider, symbol, interval).

Providers are never mixed in one cache entry, so a fallback provider cannot
contaminate another provider's history.
"""

from __future__ import annotations

import sqlite3
from dataclasses import dataclass

from marketmind.marketdata.models import Bar

Key = tuple[str, str, str]


@dataclass
class Coverage:
    from_ts: int
    to_ts: int
    tz: str
    currency: str | None
    fetched_at: int
    full_at: int


def get_coverage(conn: sqlite3.Connection, key: Key) -> Coverage | None:
    r = conn.execute(
        "SELECT from_ts, to_ts, tz, currency, fetched_at, full_at FROM coverage "
        "WHERE provider=? AND symbol=? AND interval=?", key).fetchone()
    return Coverage(**dict(r)) if r else None


def _insert_coverage(conn: sqlite3.Connection, key: Key, c: Coverage) -> None:
    conn.execute(
        "INSERT OR REPLACE INTO coverage (provider, symbol, interval, from_ts, to_ts, tz, "
        "currency, fetched_at, full_at) VALUES (?,?,?,?,?,?,?,?,?)",
        (*key, c.from_ts, c.to_ts, c.tz, c.currency, c.fetched_at, c.full_at))


def put_coverage(conn: sqlite3.Connection, key: Key, c: Coverage) -> None:
    with conn:
        _insert_coverage(conn, key, c)


def _insert_bars(conn: sqlite3.Connection, key: Key, bars: list[Bar]) -> None:
    conn.executemany(
        "INSERT OR REPLACE INTO bars (provider, symbol, interval, ts, open, high, low, close, volume) "
        "VALUES (?,?,?,?,?,?,?,?,?)",
        [(*key, b.ts, b.open, b.high, b.low, b.close, b.volume) for b in bars])


def upsert_bars(conn: sqlite3.Connection, key: Key, bars: list[Bar]) -> None:
    with conn:
        _insert_bars(conn, key, bars)


def replace(conn: sqlite3.Connection, key: Key, bars: list[Bar], c: Coverage) -> None:
    """Swap a key's whole cache and end its replays, all in one transaction."""
    with conn:
        for table in ("bars", "coverage", "replay_sessions"):
            conn.execute(f"DELETE FROM {table} WHERE provider=? AND symbol=? AND interval=?", key)
        _insert_bars(conn, key, bars)
        _insert_coverage(conn, key, c)


def clear(conn: sqlite3.Connection, key: Key) -> None:
    with conn:
        conn.execute("DELETE FROM bars WHERE provider=? AND symbol=? AND interval=?", key)
        conn.execute("DELETE FROM coverage WHERE provider=? AND symbol=? AND interval=?", key)


def _bars(rows: list[sqlite3.Row]) -> list[Bar]:
    return [Bar(r["ts"], r["open"], r["high"], r["low"], r["close"], r["volume"]) for r in rows]


def read_bars(conn: sqlite3.Connection, key: Key, start_ts: int, end_ts: int) -> list[Bar]:
    """Bars with start_ts <= ts <= end_ts, ascending."""
    return _bars(conn.execute(
        "SELECT ts, open, high, low, close, volume FROM bars "
        "WHERE provider=? AND symbol=? AND interval=? AND ts>=? AND ts<=? ORDER BY ts",
        (*key, start_ts, end_ts)).fetchall())


def last_bars(conn: sqlite3.Connection, key: Key, end_ts: int, n: int) -> list[Bar]:
    """The n newest bars with ts <= end_ts, ascending."""
    rows = conn.execute(
        "SELECT ts, open, high, low, close, volume FROM bars "
        "WHERE provider=? AND symbol=? AND interval=? AND ts<=? ORDER BY ts DESC LIMIT ?",
        (*key, end_ts, n)).fetchall()
    return _bars(rows[::-1])


def first_ts_at_or_after(conn: sqlite3.Connection, key: Key, ts: int, end_ts: int) -> int | None:
    r = conn.execute(
        "SELECT MIN(ts) AS t FROM bars WHERE provider=? AND symbol=? AND interval=? AND ts>=? AND ts<=?",
        (*key, ts, end_ts)).fetchone()
    return r["t"]


def next_bars(conn: sqlite3.Connection, key: Key, after_ts: int, end_ts: int, n: int) -> list[Bar]:
    """Up to n bars with after_ts < ts <= end_ts, ascending."""
    return _bars(conn.execute(
        "SELECT ts, open, high, low, close, volume FROM bars "
        "WHERE provider=? AND symbol=? AND interval=? AND ts>? AND ts<=? ORDER BY ts LIMIT ?",
        (*key, after_ts, end_ts, n)).fetchall())
