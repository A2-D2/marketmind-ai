"""Index check against the queries the app really runs (captured, then EXPLAINed), not hand-copied SQL."""

import re
import sqlite3
from datetime import date

from marketmind.db import connect
from marketmind.llm.ledger import UsageRecord, month_status, record_usage
from marketmind.marketdata.replay import Replay
from marketmind.marketdata.service import MarketData
from tests.fakes import FakeProvider, ny


def test_hot_queries_use_indexes(monkeypatch):
    captured: list[str] = []
    real_connect = sqlite3.connect

    def tracing_connect(*args, **kwargs):
        conn = real_connect(*args, **kwargs)
        conn.set_trace_callback(captured.append)  # statements arrive with parameters expanded
        return conn

    now = ny(2026, 3, 18, 17)
    md = MarketData([FakeProvider()], clock=lambda: now)
    with monkeypatch.context() as m:  # patch only for the workload; keep the isolated DB env
        m.setattr(sqlite3, "connect", tracing_connect)
        md.bars("MU", "1d", ny(2026, 1, 5))  # fetch + cache + read
        md.bars("MU", "1d", ny(2025, 12, 1))  # left-gap path
        replay = Replay(md)
        snap = replay.create("MU", "1d", date(2026, 1, 12))
        replay.step(snap.session_id, 3)
        later = MarketData([FakeProvider()], clock=lambda: now + 8 * 86400)
        later.bars("MU", "1d", ny(2026, 1, 5))  # weekly full refresh: cache replace path
        record_usage("r", [UsageRecord("research", "A", "gpt-4.1-mini", 1, 10, 10)], now=now)
        month_status(now)

    queries = {re.sub(r"\s+", " ", q).strip() for q in captured if q.lstrip().upper().startswith(("SELECT", "UPDATE", "DELETE"))}
    queries = {q for q in queries if not q.startswith(("SELECT * FROM sqlite_master", "PRAGMA"))}
    assert len(queries) >= 8, "workload should exercise the real queries"

    with connect() as conn:
        for q in queries:
            plan = " | ".join(r["detail"] for r in conn.execute("EXPLAIN QUERY PLAN " + q))
            assert not re.search(r"\bSCAN (bars|coverage|replay_sessions|llm_usage)\b(?! USING)", plan), f"full scan: {q}\n{plan}"
