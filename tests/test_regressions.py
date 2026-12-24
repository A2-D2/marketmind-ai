"""Regressions from the pre-commit audit: cache/replay safety, spend tracking, input rejection."""

import asyncio
import importlib.util
import os
import sys
import threading
import time
from contextlib import closing
from datetime import date
from unittest.mock import AsyncMock, MagicMock

import pytest
from agents.usage import Usage
from fastapi.testclient import TestClient

from marketmind import pipeline
from marketmind.api import app as api
from marketmind.db import ROOT, connect
from marketmind.llm import runner
from marketmind.llm.config import monthly_budget_usd
from marketmind.llm.ledger import BudgetExceeded, UsageRecord, record_usage
from marketmind.marketdata import store
from marketmind.marketdata.models import DataUnavailable, FetchResult
from marketmind.marketdata.replay import Replay, SessionGone
from marketmind.marketdata.service import MarketData
from tests.fakes import FakeProvider, ny

KEY = ("fake", "MU", "1d")


def setup(now):
    clock = [now]
    p = FakeProvider()
    return MarketData([p], clock=lambda: clock[0]), p, clock


def sql(query, *args):
    with closing(connect()) as conn, conn:
        return conn.execute(query, args).fetchall()


def test_cache_refresh_ends_replays_instead_of_jumping_ahead():
    md, _, clock = setup(ny(2026, 3, 2, 17))
    md.bars("MU", "1d", ny(2024, 1, 2))
    clock[0] = ny(2026, 3, 8, 17)
    replay = Replay(md)
    sid = replay.create("MU", "1d", date(2024, 6, 3)).session_id
    clock[0] = ny(2026, 3, 10, 17)
    md.bars("MU", "1d", ny(2026, 1, 5))  # weekly full refresh, asking for a much newer range
    with pytest.raises(SessionGone):
        replay.step(sid)


def test_step_checks_the_current_cursor_before_advancing():
    md, _, _ = setup(ny(2026, 3, 18, 17))
    replay = Replay(md)
    sid = replay.create("MU", "1d", date(2026, 1, 12)).session_id
    sql("DELETE FROM bars WHERE ts=?", ny(2026, 1, 12))
    with pytest.raises(SessionGone):
        replay.step(sid)
    assert sql("SELECT cursor_ts FROM replay_sessions")[0][0] == ny(2026, 1, 12)


def test_concurrent_steps_never_return_the_same_candle(monkeypatch):
    md, _, _ = setup(ny(2026, 3, 18, 17))
    replay = Replay(md)
    sid = replay.create("MU", "1d", date(2026, 1, 12)).session_id
    real = store.next_bars

    def slow(*args):
        out = real(*args)
        time.sleep(0.05)  # widen the read -> update window
        return out

    monkeypatch.setattr(store, "next_bars", slow)
    seen: list[int] = []
    threads = [threading.Thread(target=lambda: seen.extend(b.ts for b in replay.step(sid).new_bars))
               for _ in range(4)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert len(seen) == len(set(seen)) == 4


@pytest.mark.parametrize("start, later", [(ny(2026, 3, 2), ny(2026, 3, 17, 17)),
                                          (ny(2026, 1, 5), ny(2026, 3, 16, 17))])
def test_empty_provider_answer_is_not_recorded_as_coverage(start, later, monkeypatch):
    """yfinance turns network errors into an empty frame: both the tail and the older gap."""
    db = os.environ["MARKETMIND_DB"]  # undo() below also reverts the isolated DB setting
    md, p, clock = setup(ny(2026, 3, 16, 17))
    md.bars("MU", "1d", ny(2026, 3, 2))
    before = sql("SELECT from_ts, to_ts FROM coverage")[0]
    clock[0] = later
    monkeypatch.setattr(p, "fetch", lambda *a: FetchResult([], "America/New_York"))
    with pytest.raises(DataUnavailable):
        md.bars("MU", "1d", start)
    assert tuple(sql("SELECT from_ts, to_ts FROM coverage")[0]) == tuple(before)
    monkeypatch.undo()
    monkeypatch.setenv("MARKETMIND_DB", db)
    ts = [b.ts for b in md.bars("MU", "1d", start).bars]
    assert ts[0] == start and ny(2026, 3, 16) in ts


def test_failed_full_refresh_keeps_cache_and_sessions():
    md, p, clock = setup(ny(2026, 3, 2, 17))
    md.bars("MU", "1d", ny(2026, 1, 5))
    Replay(md).create("MU", "1d", date(2026, 2, 2))
    n = sql("SELECT COUNT(*) FROM bars")[0][0]
    clock[0] += 8 * 86400
    p.fail = True
    with pytest.raises(DataUnavailable):
        md.bars("MU", "1d", ny(2026, 1, 5))
    assert sql("SELECT COUNT(*) FROM bars")[0][0] == n
    assert sql("SELECT COUNT(*) FROM replay_sessions")[0][0] == 1


# --- LLM spend ---------------------------------------------------------------------------------

USAGE = Usage(requests=1, input_tokens=1000, output_tokens=100, total_tokens=1100)


def agent(name="A"):
    a = MagicMock(model="gpt-4.1-mini")
    a.name = name
    return a


def test_usage_is_recorded_per_call_and_for_failed_calls(monkeypatch):
    ok = MagicMock()
    ok.context_wrapper.usage = USAGE
    boom = RuntimeError("bad output")
    boom.run_data = ok  # type: ignore[attr-defined]  # what the Agents SDK attaches
    monkeypatch.setattr(runner.Runner, "run", AsyncMock(side_effect=[ok, boom]))
    asyncio.run(runner.run_agent(agent("first"), "p"))
    with pytest.raises(RuntimeError):
        asyncio.run(runner.run_agent(agent("second"), "p"))
    assert [r["agent"] for r in sql("SELECT agent FROM llm_usage ORDER BY id")] == ["first", "second"]


def test_pipeline_failure_keeps_the_spend_of_earlier_stages(monkeypatch):
    result = MagicMock()
    result.context_wrapper.usage = USAGE
    monkeypatch.setattr(runner.Runner, "run", AsyncMock(return_value=result))

    async def stage(*args, **kwargs):
        await runner.run_agent(agent(), "p")
        return MagicMock(warnings=[]), USAGE

    data = MagicMock(warnings=[])
    for name in ("get_company_financials", "get_latest_10k_evidence", "get_web_research_evidence"):
        monkeypatch.setattr(pipeline, name, MagicMock(return_value=data))
    for name in ("run_financial_research", "run_filings_research", "run_market_research"):
        monkeypatch.setattr(pipeline, name, stage)
    monkeypatch.setattr(pipeline, "build_source_map", MagicMock(return_value={}))
    monkeypatch.setattr(pipeline, "run_analyst", AsyncMock(side_effect=RuntimeError("boom")))
    with pytest.raises(RuntimeError):
        asyncio.run(pipeline.run_full_research("MU"))
    rows = sql("SELECT run_id FROM llm_usage")
    assert len(rows) == 3 and len({r[0] for r in rows}) == 1


@pytest.mark.parametrize("script", ["run_financial_agent", "run_filings_agent", "run_market_agent"])
def test_standalone_scripts_stop_at_the_budget(script, monkeypatch):
    monkeypatch.setattr("dotenv.load_dotenv", lambda *a, **k: False)  # never read the real .env
    monkeypatch.setattr(sys, "argv", [script])
    for var in ("OPENAI_API_KEY", "TAVILY_API_KEY"):
        monkeypatch.setenv(var, "test")
    monkeypatch.setenv("EDGAR_IDENTITY", "Test test@example.com")
    monkeypatch.setenv("MARKETMIND_MONTHLY_BUDGET_USD", "0.000001")
    record_usage("r", [UsageRecord("research", "A", "gpt-4.1-mini", 1, 1000, 0)])
    spec = importlib.util.spec_from_file_location(script, ROOT / "scripts" / f"{script}.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    for name in ("get_company_financials", "get_latest_10k_evidence"):
        if hasattr(module, name):
            monkeypatch.setattr(module, name, MagicMock(side_effect=AssertionError("fetched data")))
    with pytest.raises((SystemExit, BudgetExceeded), match="budget"):
        asyncio.run(module.main())


def test_empty_budget_setting_disables_the_check(monkeypatch):
    monkeypatch.setenv("MARKETMIND_MONTHLY_BUDGET_USD", "")
    assert monthly_budget_usd() is None


# --- input rejection ---------------------------------------------------------------------------

@pytest.fixture
def client(monkeypatch):
    md, _, _ = setup(ny(2026, 3, 18, 17))
    monkeypatch.setattr(api, "_md", md)
    return TestClient(api.app, raise_server_exceptions=False)


@pytest.mark.parametrize("params", [
    {"start": "2026-03-10", "end": "2026-03-01"},
    {"start": "0001-01-01"},
    {"end": "9999-12-31"},
    {"start": "2027-01-01"},
])
def test_invalid_date_ranges_are_422(client, params):
    assert client.get("/bars", params={"symbol": "MU", **params}).status_code == 422


def test_replay_rejects_absurd_start_and_futures(client):
    assert client.post("/replay", json={"symbol": "MU", "start": "0001-01-01"}).status_code == 422
    assert client.post("/replay", json={"symbol": "ES=F", "start": "2026-01-12"}).status_code == 422
    assert client.get("/bars", params={"symbol": "ES=F"}).status_code == 422
