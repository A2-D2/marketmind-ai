from marketmind.marketdata.sessions import (
    bar_end, day_start_ts, is_complete, is_regular_hours, latest_complete_start, session_date,
)
from tests.fakes import ny

NYTZ = "America/New_York"
DELAY = 1200


def test_daily_bar_complete_only_after_close_plus_delay():
    bar = ny(2026, 3, 18)  # Wed, local midnight
    assert bar_end(bar, "1d", NYTZ) == ny(2026, 3, 18, 16)
    assert not is_complete(bar, "1d", NYTZ, ny(2026, 3, 18, 14), DELAY)
    assert not is_complete(bar, "1d", NYTZ, ny(2026, 3, 18, 16, 10), DELAY)  # close passed, feed lag not
    assert is_complete(bar, "1d", NYTZ, ny(2026, 3, 18, 16, 21), DELAY)


def test_unmodelled_exchange_daily_bar_waits_for_local_midnight():
    tz = "Europe/London"
    bar = day_start_ts(session_date(ny(2026, 3, 18, 12), tz), tz)
    assert bar_end(bar, "1d", tz) == day_start_ts(session_date(bar, tz).replace(day=19), tz)
    assert is_regular_hours(ny(2026, 3, 18, 12), tz) is None


def test_intraday_bar_complete_after_its_interval():
    bar = ny(2026, 3, 18, 9, 30)
    assert not is_complete(bar, "1h", NYTZ, ny(2026, 3, 18, 10, 30), DELAY)
    assert is_complete(bar, "1h", NYTZ, ny(2026, 3, 18, 10, 51), DELAY)


def test_latest_complete_start_matches_is_complete():
    for now in (ny(2026, 3, 18, 9), ny(2026, 3, 18, 14), ny(2026, 3, 18, 17), ny(2026, 3, 21, 12)):
        start = latest_complete_start(now, "1d", NYTZ, DELAY)
        assert start == day_start_ts(session_date(start, NYTZ), NYTZ)
    # before today's close: yesterday's bar; after close + lag: today's bar
    assert latest_complete_start(ny(2026, 3, 18, 14), "1d", NYTZ, DELAY) == ny(2026, 3, 17)
    assert latest_complete_start(ny(2026, 3, 18, 17), "1d", NYTZ, DELAY) == ny(2026, 3, 18)
    now = ny(2026, 3, 18, 14, 7)
    s = latest_complete_start(now, "1h", NYTZ, DELAY)
    assert is_complete(s, "1h", NYTZ, now, DELAY) and not is_complete(s + 3600, "1h", NYTZ, now, DELAY)


def test_regular_hours_weekday_only():
    assert is_regular_hours(ny(2026, 3, 18, 10), NYTZ) is True
    assert is_regular_hours(ny(2026, 3, 18, 16, 1), NYTZ) is False
    assert is_regular_hours(ny(2026, 3, 21, 11), NYTZ) is False  # Saturday


def test_dst_midnight_stays_on_the_right_session_date():
    # US clocks change 2026-03-08; local midnight is still that calendar date's session.
    for d in (7, 8, 9):
        assert session_date(ny(2026, 3, d), NYTZ).day == d
