"""Local API for charts and replay. Bind to 127.0.0.1 only:

    uvicorn marketmind.api.app:app --app-dir src --host 127.0.0.1 --port 8765

The Next.js app proxies /api/py/* here; the browser never talks to this process directly.
"""

from __future__ import annotations

import re
import time
from datetime import date, datetime, timedelta, timezone

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Query
from pydantic import BaseModel, Field, ValidationError

from marketmind.api.study import router
from marketmind.study.ideas import refresh
from marketmind.db import ROOT
from marketmind.llm.ledger import month_status
from marketmind.marketdata.models import INTERVAL_SECONDS, DataUnavailable, UnsupportedRequest
from marketmind.marketdata.replay import MAX_STEP, Replay, ReplayView, SessionGone, Snapshot
from marketmind.marketdata.service import MarketData
from marketmind.marketdata.sessions import is_regular_hours, session_date

load_dotenv(ROOT / ".env")

app = FastAPI(title="MarketMind local API", docs_url=None, redoc_url=None)
_md: MarketData | None = None

SYMBOL_RE = re.compile(r"^[A-Z0-9][A-Z0-9.\-^=]{0,11}$")
DEFAULT_RANGE_DAYS = {"1d": 730, "1h": 120, "15m": 30, "5m": 14}
MIN_DATE = date(1900, 1, 1)


def market_data() -> MarketData:
    global _md
    if _md is None:
        _md = MarketData()
    return _md


def _symbol(raw: str) -> str:
    s = raw.strip().upper()
    if not SYMBOL_RE.match(s):
        raise HTTPException(422, "Invalid symbol.")
    return s


def _interval(raw: str) -> str:
    if raw not in INTERVAL_SECONDS:
        raise HTTPException(422, f"interval must be one of {', '.join(INTERVAL_SECONDS)}.")
    return raw


def _chart_time(ts: int, interval: str, tz: str) -> int | str:
    """lightweight-charts time: daily bars are keyed by session date, intraday by UTC epoch."""
    return session_date(ts, tz).isoformat() if interval == "1d" else ts


def _candles(bars, interval: str, tz: str) -> list[dict]:
    return [{"time": _chart_time(b.ts, interval, tz), "open": b.open, "high": b.high,
             "low": b.low, "close": b.close, "volume": b.volume} for b in bars]


def _call(fn, *args, **kwargs):
    try:
        return fn(*args, **kwargs)
    except UnsupportedRequest as exc:
        raise HTTPException(422, str(exc)) from exc
    except SessionGone as exc:
        raise HTTPException(404, str(exc)) from exc
    except DataUnavailable as exc:
        raise HTTPException(502, f"Market data unavailable: {exc}") from exc


@app.get("/health")
def health() -> dict:
    return {"ok": True}


@app.get("/bars")
def get_bars(symbol: str, interval: str = "1d", start: date | None = None, end: date | None = None,
             ind: list[str] = Query(default=[])) -> dict:
    """Complete bars only. `ind` repeats, e.g. ind=sma:20&ind=ema:50 (computed over the returned bars)."""
    sym, interval = _symbol(symbol), _interval(interval)
    md = market_data()
    now = int(md.clock())
    # Start/end dates are interpreted in UTC when the exchange tz is not yet known; the
    # range is padded and bars are filtered by true timestamps afterwards.
    start_ts = (int(datetime(start.year, start.month, start.day, tzinfo=timezone.utc).timestamp())
                if start else now - DEFAULT_RANGE_DAYS[interval] * 86400)
    end_ts = (int(datetime(end.year, end.month, end.day, tzinfo=timezone.utc).timestamp())
              + 86399 if end else None)
    today = datetime.fromtimestamp(now, timezone.utc).date()
    if any(d is not None and not MIN_DATE <= d <= today for d in (start, end)):
        raise HTTPException(422, f"Dates must be between {MIN_DATE} and today.")
    if end_ts is not None and start_ts > end_ts:
        raise HTTPException(422, "Start date must not be after end date.")
    specs = _parse_indicators(ind)
    series = _call(md.bars, sym, interval, start_ts, end_ts)
    view = ReplayView(sym, interval, series.tz, tuple(series.bars))
    return {
        "symbol": sym, "interval": interval, "provider": series.provider,
        "timezone": series.tz, "currency": series.currency,
        "delay_seconds": series.delay_seconds, "as_of": series.fetched_at,
        "regular_hours": is_regular_hours(now, series.tz),
        "bars": _candles(series.bars, interval, series.tz),
        "indicators": _lines(view, specs),
    }


class IndicatorSpec(BaseModel):
    kind: str = Field(pattern="^(sma|ema)$")
    period: int = Field(ge=2, le=200)


class ReplayStart(BaseModel):
    symbol: str
    interval: str = "1d"
    start: date
    indicators: list[IndicatorSpec] = []


class ReplayStep(BaseModel):
    n: int = Field(default=1, ge=0, le=MAX_STEP)  # 0 = refresh indicators only
    indicators: list[IndicatorSpec] = []


def _lines(view: ReplayView, specs: list[IndicatorSpec]) -> list[dict]:
    out = []
    for spec in specs[:6]:
        values = view.indicator(spec.kind, spec.period)
        out.append({"id": f"{spec.kind}{spec.period}", "points": [
            {"time": _chart_time(b.ts, view.interval, view.tz), "value": round(v, 4)}
            for b, v in zip(view.bars, values, strict=True) if v is not None]})
    return out


def _parse_indicators(raw: list[str]) -> list[IndicatorSpec]:
    try:
        return [IndicatorSpec(kind=k, period=int(n)) for k, n in (r.split(":", 1) for r in raw[:6])]
    except (ValueError, ValidationError) as exc:
        raise HTTPException(422, "ind must look like sma:20 or ema:50 (period 2-200).") from exc


def _snapshot_json(snap: Snapshot, specs: list[IndicatorSpec]) -> dict:
    v = snap.view
    return {
        "session_id": snap.session_id, "symbol": v.symbol, "interval": v.interval, "timezone": v.tz,
        "bars": _candles(snap.new_bars, v.interval, v.tz),  # create: whole context; step: new bars only
        "indicators": _lines(v, specs),                      # recomputed over revealed bars only
        "revealed": len(v.bars), "done": snap.done,
    }


@app.post("/replay")
def start_replay(body: ReplayStart) -> dict:
    sym, interval = _symbol(body.symbol), _interval(body.interval)
    if not MIN_DATE <= body.start <= date.today() - timedelta(days=1):
        raise HTTPException(422, f"Replay start must be between {MIN_DATE} and yesterday.")
    snap = _call(Replay(market_data()).create, sym, interval, body.start)
    return _snapshot_json(snap, body.indicators)


@app.post("/replay/{session_id}/step")
def step_replay(session_id: str, body: ReplayStep) -> dict:
    if not re.fullmatch(r"[0-9a-f]{16}", session_id):
        raise HTTPException(404, "Replay session not found.")
    snap = _call(Replay(market_data()).step, session_id, body.n)
    return _snapshot_json(snap, body.indicators)


@app.get("/llm/usage")
def llm_usage() -> dict:
    return month_status(time.time())


@router.post("/ideas/{idea_id}/refresh")
def refresh_outcome(idea_id: int) -> dict:
    return _call(refresh, idea_id, market_data())


app.include_router(router)
