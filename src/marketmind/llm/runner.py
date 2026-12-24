"""The one path for paid agent calls: every call's token usage lands in the ledger, success or not."""

from __future__ import annotations

import logging
from contextvars import ContextVar

from agents import Agent, RunResult, Runner

from marketmind.llm.ledger import UsageRecord, new_run_id, record_usage

# Set by the pipeline so its calls share one run_id; standalone calls get their own.
current_run_id: ContextVar[str | None] = ContextVar("llm_run_id", default=None)


async def run_agent(agent: Agent, prompt: str) -> RunResult:
    try:
        result = await Runner.run(agent, prompt)
    except Exception as exc:
        # The SDK attaches usage to its own errors; connection errors have none to record.
        _record(agent, getattr(exc, "run_data", None))
        raise
    _record(agent, result)
    return result


def _record(agent: Agent, result) -> None:
    """A ledger failure must never lose a paid result."""
    if result is None:
        return
    try:
        u = result.context_wrapper.usage
        record_usage(current_run_id.get() or new_run_id(), [UsageRecord(
            "research", agent.name, str(agent.model), u.requests, u.input_tokens, u.output_tokens)])
    except Exception as exc:
        logging.getLogger(__name__).warning("Could not record LLM usage in the ledger: %s", exc)
