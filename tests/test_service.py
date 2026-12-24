import pytest

from marketmind.marketdata.models import DataUnavailable, UnsupportedRequest
from marketmind.marketdata.service import MIN_REFRESH_S, MarketData
from tests.fakes import FakeProvider, ny

START = ny(2026, 3, 2)  # Monday


def make(now, *providers):
    clock = [now]
    return MarketData(list(providers), clock=lambda: clock[0]), clock


def test_forming_bar_is_never_returned_or_stored():
    p = FakeProvider()
    md, clock = make(ny(2026, 3, 18, 14), p)  # Wed 14:00: today's daily bar still forming
    s = md.bars("MU", "1d", START)
    assert s.bars[-1].ts == ny(2026, 3, 17)
    clock[0] = ny(2026, 3, 18, 16, 10)  # market closed but feed lag not elapsed
    assert md.bars("MU", "1d", START).bars[-1].ts == ny(2026, 3, 17)
    clock[0] = ny(2026, 3, 18, 16, 30)
    assert md.bars("MU", "1d", START).bars[-1].ts == ny(2026, 3, 18)


def test_second_call_hits_cache_and_gaps_only_are_fetched():
    p = FakeProvider()
    md, clock = make(ny(2026, 3, 18, 14), p)
    md.bars("MU", "1d", START)
    assert len(p.calls) == 1
    md.bars("MU", "1d", START)
    md.bars("MU", "1d", ny(2026, 3, 5))  # inside coverage
    assert len(p.calls) == 1

    md.bars("MU", "1d", ny(2026, 2, 2))  # older: one left-gap fetch ending at old coverage start
    assert len(p.calls) == 2 and p.calls[1][2] == START
    assert md.bars("MU", "1d", ny(2026, 2, 2)).bars[0].ts == ny(2026, 2, 2)


def test_tail_refresh_is_throttled_and_fetches_only_new_edge():
    p = FakeProvider()
    md, clock = make(ny(2026, 3, 18, 17), p)  # after close: Wed bar is final
    md.bars("MU", "1d", START)
    clock[0] += 10 * 3600  # Thu 03:00: nothing new yet (Thursday's bar not complete)
    md.bars("MU", "1d", START)
    assert len(p.calls) == 1
    clock[0] = ny(2026, 3, 19, 16, 30)  # Thursday final
    s = md.bars("MU", "1d", START)
    assert len(p.calls) == 2 and p.calls[1][1] == ny(2026, 3, 18)  # tail only, from old edge
    assert s.bars[-1].ts == ny(2026, 3, 19)
    md.bars("MU", "1d", START)  # same instant again -> throttled / no new bar
    assert len(p.calls) == 2
    assert MIN_REFRESH_S >= 30


def test_historical_range_never_touches_the_newest_edge():
    p = FakeProvider()
    md, _ = make(ny(2026, 3, 18, 14), p)
    s = md.bars("MU", "1d", START, ny(2026, 3, 10))
    assert s.bars[-1].ts == ny(2026, 3, 10)
    assert md.bars("MU", "1d", START, ny(2026, 3, 10)).bars == s.bars
    assert len(p.calls) == 1


def test_weekend_gap_is_covered_not_refetched():
    p = FakeProvider()
    md, clock = make(ny(2026, 3, 21, 12), p)  # Saturday
    s = md.bars("MU", "1d", START)
    assert s.bars[-1].ts == ny(2026, 3, 20)  # Friday
    clock[0] += 3600
    md.bars("MU", "1d", START)
    assert len(p.calls) == 1


def test_fallback_to_second_provider_keeps_caches_separate():
    bad, good = FakeProvider("bad", fail=True), FakeProvider("good")
    md, _ = make(ny(2026, 3, 18, 14), bad, good)
    s = md.bars("MU", "1d", START)
    assert s.provider == "good" and s.bars
    md.bars("MU", "1d", START)
    assert len(good.calls) == 1  # second call served from the "good" cache


def test_all_providers_failing_raises_data_unavailable():
    md, _ = make(ny(2026, 3, 18, 14), FakeProvider(fail=True))
    with pytest.raises(DataUnavailable):
        md.bars("MU", "1d", START)


def test_unsupported_interval_and_lookback():
    md, _ = make(ny(2026, 3, 18, 14), FakeProvider())
    with pytest.raises(UnsupportedRequest):
        md.bars("MU", "2m", START)
    with pytest.raises(UnsupportedRequest):
        md.bars("MU", "5m", ny(2025, 1, 6))  # beyond 55-day lookback


def test_intraday_bars_only_complete_ones():
    md, _ = make(ny(2026, 3, 18, 12, 0), FakeProvider())
    s = md.bars("MU", "1h", ny(2026, 3, 16))
    last = s.bars[-1].ts
    assert last + 3600 + 1200 <= ny(2026, 3, 18, 12, 0)
    assert last == ny(2026, 3, 18, 10, 30)  # 11:30 bar ends 12:30


def test_full_refresh_after_a_week_repulls_history():
    p = FakeProvider()
    md, clock = make(ny(2026, 3, 18, 17), p)
    md.bars("MU", "1d", START)
    clock[0] += 8 * 86400
    md.bars("MU", "1d", START)
    assert len(p.calls) == 2 and p.calls[1][1] == START  # whole range re-pulled
