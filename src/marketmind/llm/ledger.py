"""LLM token + cost ledger (SQLite) and monthly budget status.

Costs are ESTIMATES: tokens come from the provider's usage object, prices from the
table below. Cached-input discounts are ignored, so the estimate leans high.
Verify PRICES_PER_MTOK against the provider's current price list before relying on it.

The monthly budget is a SOFT, local check, not a spending limit: it only sees runs logged
in this database (not other machines or keys, Tavily, or price changes) and is checked
before a run starts, so one run can overshoot it. For a hard cap set a limit in the
provider's dashboard.
"""

from __future__ import annotations

import time
import uuid
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone

from marketmind.db import connect
from marketmind.llm.config import monthly_budget_usd

# model -> (USD per 1M input tokens, USD per 1M output tokens)
PRICES_PER_MTOK: dict[str, tuple[float, float]] = {
    "gpt-4.1-mini": (0.40, 1.60),
    "gpt-4.1": (2.00, 8.00),
    "gpt-4.1-nano": (0.10, 0.40),
    "gpt-4o-mini": (0.15, 0.60),
}
WARN_FRACTION = 0.8


class BudgetExceeded(RuntimeError):
    pass


def estimate_cost(model: str, input_tokens: int, output_tokens: int) -> tuple[float, bool]:
    """(estimated USD, priced). Unknown models cost 0 and priced=False so callers can flag it."""
    price = PRICES_PER_MTOK.get(model)
    if price is None:
        return 0.0, False
    return (input_tokens * price[0] + output_tokens * price[1]) / 1_000_000, True


@dataclass
class UsageRecord:
    feature: str
    agent: str
    model: str
    requests: int
    input_tokens: int
    output_tokens: int


def new_run_id() -> str:
    return uuid.uuid4().hex[:12]


def record_usage(run_id: str, records: list[UsageRecord], now: float | None = None) -> None:
    ts = int(now if now is not None else time.time())
    rows = []
    for r in records:
        cost, priced = estimate_cost(r.model, r.input_tokens, r.output_tokens)
        rows.append((run_id, ts, r.feature, r.agent, r.model, r.requests,
                     r.input_tokens, r.output_tokens, cost, int(priced)))
    with closing(connect()) as conn, conn:
        conn.executemany(
            "INSERT INTO llm_usage (run_id, ts, feature, agent, model, requests, input_tokens, "
            "output_tokens, est_cost_usd, priced) VALUES (?,?,?,?,?,?,?,?,?,?)", rows)


def _month_bounds(now: float) -> tuple[str, int, int]:
    """Calendar month in UTC: (label 'YYYY-MM', start epoch, next-month start epoch)."""
    d = datetime.fromtimestamp(now, timezone.utc)
    start = datetime(d.year, d.month, 1, tzinfo=timezone.utc)
    nxt = datetime(d.year + (d.month == 12), d.month % 12 + 1, 1, tzinfo=timezone.utc)
    return start.strftime("%Y-%m"), int(start.timestamp()), int(nxt.timestamp())


def month_status(now: float | None = None) -> dict:
    """Spend this UTC month vs budget. status: ok | warning (>=80%) | exceeded | no_budget."""
    now = now if now is not None else time.time()
    label, lo, hi = _month_bounds(now)
    with closing(connect()) as conn:
        rows = conn.execute(
            "SELECT feature, SUM(est_cost_usd) AS cost, SUM(input_tokens + output_tokens) AS tokens, "
            "MIN(priced) AS all_priced FROM llm_usage WHERE ts >= ? AND ts < ? GROUP BY feature",
            (lo, hi)).fetchall()
    spent = sum(r["cost"] for r in rows)
    budget = monthly_budget_usd()
    if budget is None:
        status, remaining = "no_budget", None
    else:
        remaining = max(budget - spent, 0.0)
        status = "exceeded" if spent >= budget else "warning" if spent >= WARN_FRACTION * budget else "ok"
    return {
        "month": label,
        "spent_usd": round(spent, 4),
        "budget_usd": budget,
        "remaining_usd": None if remaining is None else round(remaining, 4),
        "status": status,
        "estimate": True,
        "unpriced_models": any(not r["all_priced"] for r in rows),
        "by_feature": {r["feature"]: round(r["cost"], 4) for r in rows},
    }


def check_budget(now: float | None = None) -> None:
    """Raise BudgetExceeded before a paid run starts if this month's budget is used up."""
    s = month_status(now)
    if s["status"] == "exceeded":
        raise BudgetExceeded(
            f"Monthly LLM budget reached: ~${s['spent_usd']:.2f} of ${s['budget_usd']:.2f} "
            f"estimated for {s['month']} (soft local budget, not a provider limit). "
            "Raise MARKETMIND_MONTHLY_BUDGET_USD or wait for next month."
        )
