# AGENTS.md: shared engineering instructions

Read this first. Read a `docs/` file only when the task touches its topic (see "Docs index").

## Product

MarketMind is a **personal, AI-assisted trading learning and research environment**. It is not a
TradingView or broker replacement. Priorities, in order:

1. Learn concepts and market behaviour (replay, worked historical examples).
2. Strategy experimentation and deterministic backtesting.
3. AI-assisted explanations and trade reviews.
4. Personal progress and lessons learned.
5. Evidence-cited company research (exists today).

Live monitoring is secondary. Market data is free and delayed; always label it so.
Budget: about $5/month, nearly all of it LLM calls. No paid services unless asked.

## Run and check

```bash
pip install -r requirements.txt -r requirements-dev.txt          # Python 3.12, venv at .venv
.venv/bin/uvicorn marketmind.api.app:app --app-dir src --host 127.0.0.1 --port 8765
cd frontend && npm install && npm run dev                         # http://localhost:3000

# Before calling work done (all must pass):
.venv/bin/pytest && .venv/bin/ruff check . && .venv/bin/pyright
cd frontend && npm run lint && npm run typecheck && npm test && npm run build
```

Research CLI (paid: OpenAI + Tavily; ask before running): `python scripts/run_full_research.py MU`.

## Layout

```
src/marketmind/
  data/        research data sources (yfinance snapshot, SEC 10-K, Tavily, peer resolver)
  agents/      research LLM agents + validation + retry (financial, filings, market, analyst, writer)
  pipeline.py  sequential research orchestration, usage + cost capture
  marketdata/  provider interface, Yahoo provider, SQLite cache, sessions, indicators, replay
  llm/         per-role model config, price table, usage ledger, soft budget
  api/app.py   local FastAPI (127.0.0.1 only)
  db.py        SQLite schema + connect()
frontend/      Next.js 16 app: /, /markets, /research; /api/py proxy; design tokens in app/globals.css
tests/         pytest; fakes in tests/fakes.py (no network)
docs/          ARCHITECTURE, ROADMAP, STRATEGIES
```

## Hard rules

- **No look-ahead.** Anything that sees market data during a replay or backtest receives only data up to the
  cursor. Use `ReplayView` (see docs/ARCHITECTURE.md). Never pass the store, a session, or a full series to
  indicators, strategies or agent tools. New data-consuming code needs a test that future bars cannot reach it.
- **Python calculates, LLMs explain.** Prices, indicators, fills, P&L and metrics are deterministic Python. An LLM
  may interpret or propose, never compute a number that the UI or a report shows.
- **Only complete candles** are stored or shown. Respect provider delay. Do not weaken `marketdata/sessions.py`.
- **Cost.** Estimate every LLM call to the ledger (`llm/ledger.py`). The budget is a soft local estimate, not a
  spending limit; never describe it as a guarantee. Minimise calls, context size and retries; dedupe and cache.
  Distinguish calls per post from calls per place when changing pipelines. Say which numbers are estimates or mocks.
- **Models** come from `llm/config.py` (`get_agent_model(role)`). No model names elsewhere.
- **Secrets** stay in `.env`. Never log keys. Ask before paid calls or production data in tests.

## Standards

- Simple over clever. No premature abstraction, wrapper-only layers, or speculative options. Three similar lines
  beat a framework. Add a dependency only with a clear need (state the need); no paid services.
- Strong types (Pyright standard on new Python, `strict` TypeScript). Clear names, small focused modules.
- SQL: parameterised, set-based, no N+1. Verify indexes against real queries (`tests/test_query_plans.py`
  captures and EXPLAINs the queries the app runs). Add an index only for a query that needs it.
- Cache expensive work without hiding stale data (see freshness rules in docs/ARCHITECTURE.md).
- Tests assert behaviour (no future leakage, caching/freshness, cost/budget, API contracts), not implementation
  details. Small fixtures; no network; no real keys.
- Reuse existing helpers before writing new ones. Match local patterns. Do not clean up unrelated code;
  flag unrelated bugs separately.
- Frontend: tokens only (no hard-coded colours; chart colours are read from CSS variables). Light, editorial,
  minimal: few cards and badges, small radii, motion only for state changes, no UI libraries beyond what exists.
  Honour `prefers-reduced-motion`. Every control must work; no placeholder pages or fake metrics.
- Next.js here is v16 with breaking changes. Before writing Next code read the relevant guide in
  `frontend/node_modules/next/dist/docs/` (see `frontend/AGENTS.md`).
- Pagination or list changes: trace backend and UI next-page behaviour; filters must restart the list.
- Auth, permissions or user-supplied URLs: verify the boundary in code and run a security review.

## Git

Check `git branch --show-current` and `git status` first. Do not stage, commit or push without explicit approval.
Never commit `.env`, `data/`, `outputs/`, `.playwright-mcp/`, screenshots or other generated artefacts.

## Docs index

| Read | When |
|---|---|
| docs/ARCHITECTURE.md | touching market data, replay, SQLite, API, LLM config/cost, frontend structure or design tokens |
| docs/ROADMAP.md | planning, scoping a milestone, checking status or acceptance criteria |
| docs/STRATEGIES.md | building the backtest engine, strategies, metrics or strategy experiments |
