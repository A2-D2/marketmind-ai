"""Single place that decides which model each agent role uses, and the monthly budget.

Model resolution per role: MARKETMIND_MODEL_<ROLE> -> OPENAI_MODEL -> DEFAULT_MODEL,
so existing `.env` files keep working unchanged.

Provider: only "openai" exists today. MARKETMIND_LLM_PROVIDER=local is reserved for an
OpenAI-compatible local server (e.g. Ollama); it is intentionally not built yet and
fails loudly rather than silently falling back to a paid API.
"""

from __future__ import annotations

import os

DEFAULT_MODEL = "gpt-4.1-mini"
DEFAULT_MONTHLY_BUDGET_USD = 5.0

# research = financial + filings + market agents; the others map 1:1 to an agent.
ROLES = ("research", "analyst", "writer", "tutor")


def llm_provider() -> str:
    provider = os.getenv("MARKETMIND_LLM_PROVIDER", "openai").strip().lower() or "openai"
    if provider != "openai":
        raise NotImplementedError(
            f"LLM provider {provider!r} is not implemented yet (only 'openai'). "
            "Local-model support is planned; see llm/config.py."
        )
    return provider


def get_agent_model(role: str) -> str:
    """Model name to pass to `agents.Agent(model=...)` for a role."""
    if role not in ROLES:
        raise ValueError(f"Unknown LLM role {role!r}; expected one of {ROLES}.")
    llm_provider()
    for var in (f"MARKETMIND_MODEL_{role.upper()}", "OPENAI_MODEL"):
        value = os.getenv(var, "").strip()
        if value:
            return value
    return DEFAULT_MODEL


def monthly_budget_usd() -> float | None:
    """Monthly LLM budget in USD. None (env set to 0 or empty) disables the check."""
    raw = os.getenv("MARKETMIND_MONTHLY_BUDGET_USD")
    if raw is None:
        return DEFAULT_MONTHLY_BUDGET_USD
    if not raw.strip():
        return None
    try:
        value = float(raw)
    except ValueError:
        raise ValueError(f"MARKETMIND_MONTHLY_BUDGET_USD must be a number, got {raw!r}") from None
    return value if value > 0 else None
