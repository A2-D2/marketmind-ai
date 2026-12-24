import dataclasses
import random
from contextlib import closing
from datetime import date

import pytest
from fastapi.testclient import TestClient

from marketmind.api import app as api
from marketmind.db import connect
from marketmind.marketdata import store
from marketmind.marketdata.indicators import ema, sma
from marketmind.marketdata.models import UnsupportedRequest
from marketmind.marketdata.replay import MAX_STEP, Replay, ReplayView, SessionGone
from marketmind.marketdata.service import MarketData
from tests.fakes import FakeProvider, ny

NOW = ny(2026, 3, 18, 17)  # Wed after close: every weekday bar up to Wed is final
START = date(2026, 1, 12)


@pytest.fixture
def md():
    return MarketData([FakeProvider()], clock=lambda: NOW)


def cached_ts() -> list[int]:
    with closing(connect()) as conn:
        return [r["ts"] for r in conn.execute("SELECT ts FROM bars ORDER BY ts")]


def test_create_reveals_nothing_after_the_cursor(md):
    snap = Replay(md).create("MU", "1d", START)
    cursor = ny(2026, 1, 12)
    assert snap.view.bars[-1].ts == cursor
    assert max(b.ts for b in snap.view.bars) <= cursor
    assert max(cached_ts()) > cursor, "test is meaningless unless future bars exist in the cache"
    assert not snap.done


def test_every_step_only_reveals_the_next_bars(md):
    r = Replay(md)
    snap = r.create("MU", "1d", START)
    seen = {b.ts for b in snap.view.bars}
    all_ts = cached_ts()
    cursor = snap.view.bars[-1].ts
    for _ in range(5):
        snap = r.step(snap.session_id, 1)
        assert len(snap.new_bars) == 1
        assert snap.new_bars[0].ts == min(t for t in all_ts if t > cursor)  # strictly the next bar
        cursor = snap.new_bars[0].ts
        assert max(b.ts for b in snap.view.bars) == cursor
        seen |= {b.ts for b in snap.view.bars}
    assert seen == {t for t in all_ts if t <= cursor and t >= snap.view.bars[0].ts}


def test_step_to_the_end_is_clamped_and_marks_done(md):
    r = Replay(md)
    snap = r.create("MU", "1d", START)
    last = max(cached_ts())
    while not snap.done:
        snap = r.step(snap.session_id, MAX_STEP)
    assert snap.view.bars[-1].ts == last
    again = r.step(snap.session_id, 5)
    assert again.new_bars == () and again.done


def test_view_has_no_handle_on_future_data(md):
    snap = Replay(md).create("MU", "1d", START)
    assert {f.name for f in dataclasses.fields(ReplayView)} == {"symbol", "interval", "tz", "bars"}
    assert isinstance(snap.view.bars, tuple)
    with pytest.raises(dataclasses.FrozenInstanceError):
        snap.view.bars = ()  # type: ignore[misc]
    assert not hasattr(snap.view, "step") and not hasattr(snap.view, "session_id")


def test_replay_start_too_recent_or_unknown_session(md):
    r = Replay(md)
    with pytest.raises(UnsupportedRequest):
        r.create("MU", "1d", date(2026, 3, 18))  # nothing left to reveal
    with pytest.raises(SessionGone):
        r.step("deadbeefdeadbeef")


def test_cleared_cache_ends_session_cleanly(md):
    r = Replay(md)
    snap = r.create("MU", "1d", START)
    with closing(connect()) as conn:
        store.clear(conn, ("fake", "MU", "1d"))
    with pytest.raises(SessionGone):
        r.step(snap.session_id)


@pytest.mark.parametrize("fn", [sma, ema])
def test_indicators_are_causal(fn):
    rng = random.Random(7)
    values = [100 + rng.uniform(-5, 5) for _ in range(120)]
    full = fn(values, 10)
    for k in range(1, len(values) + 1):
        assert fn(values[:k], 10) == full[:k], f"indicator at {k} depends on later data"


def test_indicator_values():
    assert sma([1, 2, 3, 4], 2) == [None, 1.5, 2.5, 3.5]
    assert ema([1, 2, 3, 4], 2) == [None, 1.5, pytest.approx(2.5), pytest.approx(3.5)]
    assert sma([1.0], 3) == [None]


def test_view_indicator_matches_visible_slice_only(md):
    r = Replay(md)
    snap = r.create("MU", "1d", START)
    for _ in range(3):
        snap = r.step(snap.session_id, 2)
        closes = [b.close for b in snap.view.bars]
        assert snap.view.indicator("sma", 5) == sma(closes, 5)
        assert len(snap.view.indicator("sma", 5)) == len(snap.view.bars)


# --- HTTP layer: what the browser can actually see --------------------------------------------

@pytest.fixture
def client(md, monkeypatch):
    monkeypatch.setattr(api, "_md", md)
    monkeypatch.setattr(api, "date", type("D", (date,), {"today": staticmethod(lambda: date(2026, 3, 18))}))
    return TestClient(api.app)


def test_http_replay_never_serialises_a_future_candle(client):
    body = {"symbol": "mu", "interval": "1d", "start": "2026-01-12",
            "indicators": [{"kind": "sma", "period": 5}]}
    r = client.post("/replay", json=body)
    assert r.status_code == 200, r.text
    first = r.json()
    sid = first["session_id"]
    shown = {b["time"] for b in first["bars"]}
    assert max(shown) == "2026-01-12"
    cursor = "2026-01-12"
    for _ in range(4):
        step = client.post(f"/replay/{sid}/step", json={"n": 3, "indicators": body["indicators"]})
        assert step.status_code == 200
        j = step.json()
        shown |= {b["time"] for b in j["bars"]}
        cursor = max(b["time"] for b in j["bars"])
        for line in j["indicators"]:
            assert max(p["time"] for p in line["points"]) <= cursor  # indicators stop at the cursor
        assert max(shown) == cursor
    # the cache holds later bars, yet none of them appeared in any response
    assert max(cached_ts()) > ny(2026, 1, 28)
    assert all(t <= cursor for t in shown)


def test_http_rejects_client_supplied_cursor_and_bad_input(client):
    sid = client.post("/replay", json={"symbol": "MU", "start": "2026-01-12"}).json()["session_id"]
    assert client.post(f"/replay/{sid}/step", json={"n": MAX_STEP + 1}).status_code == 422
    assert client.post(f"/replay/{sid}/step", json={"n": 1, "cursor": "2026-03-01"}).json()["bars"][0]["time"] == "2026-01-13"
    assert client.post("/replay/not-an-id/step", json={}).status_code == 404
    assert client.post("/replay", json={"symbol": "../etc", "start": "2026-01-12"}).status_code == 422
    assert client.post("/replay", json={"symbol": "MU", "interval": "2m", "start": "2026-01-12"}).status_code == 422
    assert client.post("/replay", json={"symbol": "MU", "start": "2026-03-18"}).status_code == 422


def test_http_bars_returns_only_complete_daily_bars(client):
    j = client.get("/bars", params={"symbol": "MU", "interval": "1d", "start": "2026-03-02"}).json()
    assert j["bars"][-1]["time"] == "2026-03-18"  # market closed at NOW (17:00) + lag passed
    assert j["delay_seconds"] == 1200 and j["timezone"] == "America/New_York"
    assert j["regular_hours"] is False


def test_http_live_bars_include_indicators_and_step_zero_does_not_advance(client):
    j = client.get("/bars", params={"symbol": "MU", "start": "2026-03-02", "ind": ["sma:3", "ema:3"]}).json()
    assert [line["id"] for line in j["indicators"]] == ["sma3", "ema3"]
    assert client.get("/bars", params={"symbol": "MU", "ind": "sma:abc"}).status_code == 422
    sid = client.post("/replay", json={"symbol": "MU", "start": "2026-01-12"}).json()["session_id"]
    z = client.post(f"/replay/{sid}/step", json={"n": 0, "indicators": [{"kind": "sma", "period": 5}]}).json()
    assert z["bars"] == [] and z["indicators"][0]["points"][-1]["time"] == "2026-01-12"
