"""Provider interface + configured-provider registry.

Add a provider by implementing `MarketDataProvider` in its own module and listing it
in `_registry()`. Order in MARKETMIND_DATA_PROVIDERS (default "yahoo") is the fallback order.
"""

from __future__ import annotations

import os
from typing import Protocol

from marketmind.marketdata.models import FetchResult


class MarketDataProvider(Protocol):
    name: str
    delay_seconds: int  # how far behind real time the feed runs (bars are held back this long)
    # interval -> max calendar days of history the provider serves (None = unlimited).
    # An interval missing from this dict is unsupported.
    max_lookback_days: dict[str, int | None]

    def fetch(self, symbol: str, interval: str, start_ts: int, end_ts: int) -> FetchResult:
        """Bars with start_ts <= bar.ts <= end_ts (extras are fine, the service filters).

        Raise DataUnavailable on provider failure or an unknown symbol.
        """
        ...


def _registry() -> dict[str, type]:
    from marketmind.marketdata.yahoo import YahooProvider

    return {"yahoo": YahooProvider}


def configured_providers() -> list[MarketDataProvider]:
    names = [n.strip().lower() for n in os.getenv("MARKETMIND_DATA_PROVIDERS", "yahoo").split(",")]
    registry = _registry()
    unknown = [n for n in names if n and n not in registry]
    if unknown:
        raise ValueError(f"Unknown market data provider(s): {', '.join(unknown)}. Known: {', '.join(registry)}")
    return [registry[n]() for n in names if n]
