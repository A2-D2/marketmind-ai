"""Provider-neutral market data types. App code depends on these, never on a vendor's."""

from __future__ import annotations

from dataclasses import dataclass, field

# Supported bar sizes -> seconds. Daily is defined by the exchange session, not 86400s.
INTERVAL_SECONDS = {"5m": 300, "15m": 900, "1h": 3600, "1d": 86400}


class DataUnavailable(RuntimeError):
    """A provider failed or returned nothing usable."""


class UnsupportedRequest(ValueError):
    """The request cannot be served (bad interval, history older than the provider allows...)."""


@dataclass(frozen=True, slots=True)
class Bar:
    ts: int  # UTC epoch seconds of the bar START (daily bars: exchange-local midnight)
    open: float
    high: float
    low: float
    close: float
    volume: int


@dataclass
class FetchResult:
    bars: list[Bar]  # may include the still-forming bar; the service drops it
    exchange_tz: str | None  # IANA name, e.g. "America/New_York"
    currency: str | None = None
    warnings: list[str] = field(default_factory=list)
