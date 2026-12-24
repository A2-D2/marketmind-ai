"""One local SQLite file for bar cache, replay sessions and the LLM cost ledger.

Path: $MARKETMIND_DB, else <repo>/data/marketmind.db (gitignored). A fresh
connection per call is cheap and safe across FastAPI worker threads.
"""

from __future__ import annotations

import os
import sqlite3
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
DEFAULT_DB = ROOT / "data" / "marketmind.db"

# Bar timestamps (ts) are UTC epoch seconds of the bar START for every interval.
SCHEMA = """
CREATE TABLE IF NOT EXISTS bars (
    provider TEXT NOT NULL, symbol TEXT NOT NULL, interval TEXT NOT NULL, ts INTEGER NOT NULL,
    open REAL NOT NULL, high REAL NOT NULL, low REAL NOT NULL, close REAL NOT NULL,
    volume INTEGER NOT NULL,
    PRIMARY KEY (provider, symbol, interval, ts)
) WITHOUT ROWID;

-- One contiguous range per (provider, symbol, interval): every complete bar with
-- from_ts <= ts <= to_ts has been fetched (an empty stretch means "no bars exist").
CREATE TABLE IF NOT EXISTS coverage (
    provider TEXT NOT NULL, symbol TEXT NOT NULL, interval TEXT NOT NULL,
    from_ts INTEGER NOT NULL, to_ts INTEGER NOT NULL,
    tz TEXT NOT NULL, currency TEXT,
    fetched_at INTEGER NOT NULL,   -- last time the tail was refreshed
    full_at INTEGER NOT NULL,      -- last time the whole range was (re)pulled
    PRIMARY KEY (provider, symbol, interval)
);

-- The full series is never held by a session: only the cursor is stored, and every
-- read is bounded by it (see marketdata/replay.py).
CREATE TABLE IF NOT EXISTS replay_sessions (
    id TEXT PRIMARY KEY, provider TEXT NOT NULL, symbol TEXT NOT NULL, interval TEXT NOT NULL,
    tz TEXT NOT NULL,
    context_from_ts INTEGER NOT NULL, start_ts INTEGER NOT NULL,
    cursor_ts INTEGER NOT NULL, end_ts INTEGER NOT NULL,
    created_at INTEGER NOT NULL
);

CREATE INDEX IF NOT EXISTS replay_sessions_created ON replay_sessions (created_at);  -- TTL purge
CREATE INDEX IF NOT EXISTS replay_sessions_key ON replay_sessions (provider, symbol, interval);  -- cache replace

CREATE TABLE IF NOT EXISTS llm_usage (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL, ts INTEGER NOT NULL, feature TEXT NOT NULL, agent TEXT NOT NULL,
    model TEXT NOT NULL, requests INTEGER NOT NULL,
    input_tokens INTEGER NOT NULL, output_tokens INTEGER NOT NULL,
    est_cost_usd REAL NOT NULL,
    priced INTEGER NOT NULL        -- 0 = model missing from the price table (cost counted as 0)
);
CREATE INDEX IF NOT EXISTS llm_usage_ts ON llm_usage (ts);

CREATE TABLE IF NOT EXISTS progress (
    lesson TEXT PRIMARY KEY, answer TEXT NOT NULL, complete INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS documents (
    id INTEGER PRIMARY KEY, digest TEXT UNIQUE NOT NULL, title TEXT NOT NULL,
    source TEXT NOT NULL, filename TEXT, imported TEXT DEFAULT CURRENT_TIMESTAMP, parts INTEGER NOT NULL
);
CREATE VIRTUAL TABLE IF NOT EXISTS passages USING fts5(
    doc UNINDEXED, part UNINDEXED, title, body, tokenize='porter unicode61'
);
CREATE TABLE IF NOT EXISTS ideas (
    id INTEGER PRIMARY KEY, source TEXT NOT NULL, published TEXT NOT NULL, original TEXT NOT NULL,
    details TEXT NOT NULL, outcome TEXT, UNIQUE(source,published,original)
);
CREATE TABLE IF NOT EXISTS tutor_cache (digest TEXT PRIMARY KEY, response TEXT NOT NULL);
"""


def connect() -> sqlite3.Connection:
    path = Path(os.getenv("MARKETMIND_DB") or DEFAULT_DB)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path, timeout=10)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.executescript(SCHEMA)
    return conn
