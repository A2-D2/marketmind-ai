from datetime import datetime, timezone

import pytest

from marketmind.llm.config import DEFAULT_MODEL, get_agent_model, llm_provider, monthly_budget_usd
from marketmind.llm.ledger import (
    BudgetExceeded, UsageRecord, check_budget, estimate_cost, month_status, record_usage,
)
from marketmind.pipeline import AgentUsage, ResearchRun


def ts(y, m, d, hh=12):
    return datetime(y, m, d, hh, tzinfo=timezone.utc).timestamp()


def test_model_resolution_order(monkeypatch):
    assert get_agent_model("analyst") == DEFAULT_MODEL
    monkeypatch.setenv("OPENAI_MODEL", "gpt-4.1")
    assert get_agent_model("analyst") == "gpt-4.1"  # legacy env still honoured
    monkeypatch.setenv("MARKETMIND_MODEL_ANALYST", "gpt-4.1-nano")
    assert get_agent_model("analyst") == "gpt-4.1-nano"
    assert get_agent_model("writer") == "gpt-4.1"
    assert get_agent_model("tutor") == "gpt-4.1"
    with pytest.raises(ValueError):
        get_agent_model("unknown")


def test_local_provider_is_reserved_not_silently_used(monkeypatch):
    monkeypatch.setenv("MARKETMIND_LLM_PROVIDER", "local")
    with pytest.raises(NotImplementedError):
        llm_provider()
    with pytest.raises(NotImplementedError):
        get_agent_model("research")


def test_cost_estimate_and_unpriced_model():
    cost, priced = estimate_cost("gpt-4.1-mini", 48_137, 11_271)
    assert priced and cost == pytest.approx(0.0193 + 0.0180, abs=1e-4)
    assert estimate_cost("mystery-model", 1000, 1000) == (0.0, False)


def test_budget_default_override_and_disable(monkeypatch):
    assert monthly_budget_usd() == 5.0
    monkeypatch.setenv("MARKETMIND_MONTHLY_BUDGET_USD", "2.5")
    assert monthly_budget_usd() == 2.5
    monkeypatch.setenv("MARKETMIND_MONTHLY_BUDGET_USD", "0")
    assert monthly_budget_usd() is None
    monkeypatch.setenv("MARKETMIND_MONTHLY_BUDGET_USD", "abc")
    with pytest.raises(ValueError):
        monthly_budget_usd()


def test_month_status_thresholds_and_enforcement(monkeypatch):
    monkeypatch.setenv("MARKETMIND_MONTHLY_BUDGET_USD", "1")
    now = ts(2026, 3, 15)
    assert month_status(now)["status"] == "ok"
    # gpt-4.1-mini: 1M in + 0 out = $0.40 ; 2 rows = $0.80 -> warning (>= 80%)
    rec = [UsageRecord("research", "A", "gpt-4.1-mini", 1, 1_000_000, 0)]
    record_usage("r1", rec, now=now)
    record_usage("r2", rec, now=now)
    s = month_status(now)
    assert s["status"] == "warning" and s["spent_usd"] == 0.8 and s["remaining_usd"] == 0.2
    check_budget(now)  # still allowed
    record_usage("r3", rec, now=now)
    assert month_status(now)["status"] == "exceeded"
    with pytest.raises(BudgetExceeded):
        check_budget(now)


def test_spend_resets_on_the_first_of_the_month(monkeypatch):
    monkeypatch.setenv("MARKETMIND_MONTHLY_BUDGET_USD", "0.1")
    record_usage("r", [UsageRecord("research", "A", "gpt-4.1-mini", 1, 1_000_000, 0)], now=ts(2026, 1, 31, 23))
    assert month_status(ts(2026, 1, 31, 23, ))["status"] == "exceeded"
    assert month_status(ts(2026, 2, 1, 0))["spent_usd"] == 0
    assert month_status(ts(2026, 2, 1, 0))["month"] == "2026-02"
    check_budget(ts(2026, 2, 1, 0))


def test_unpriced_models_are_flagged_not_hidden(monkeypatch):
    record_usage("r", [UsageRecord("research", "A", "mystery", 1, 10, 10)], now=ts(2026, 3, 1))
    s = month_status(ts(2026, 3, 2))
    assert s["unpriced_models"] is True and s["spent_usd"] == 0


def test_no_budget_status(monkeypatch):
    monkeypatch.setenv("MARKETMIND_MONTHLY_BUDGET_USD", "0")
    s = month_status(ts(2026, 3, 1))
    assert s["status"] == "no_budget" and s["budget_usd"] is None and s["remaining_usd"] is None


def test_run_details_lines_still_match_the_frontend_parser():
    """frontend/lib/report.ts parses these bullet lines from saved reports; keep them compatible."""
    import re
    run = ResearchRun("MU")
    run.usage.append(AgentUsage("FinancialResearchAgent", 2, 4152, 975, 5127, "gpt-4.1-mini", 0.0032))
    run.usage.append(AgentUsage("WriterAgent", 1, 5223, 1245, 6468, "gpt-4.1-mini", 0.0041))
    lines = ["- " + line for line in run.usage_lines()]
    pattern = re.compile(r"^- (.+?): requests=([\d,]+), input=([\d,]+), output=([\d,]+), total=([\d,]+)")
    parsed = [m.group(1) for line in lines if (m := pattern.match(line))]
    assert parsed == ["FinancialResearchAgent", "WriterAgent", "Combined"]
    assert any(line.startswith("- Tavily requests: ") for line in lines)
    assert any(line.startswith("- Estimated LLM cost: $0.0073") for line in lines)
