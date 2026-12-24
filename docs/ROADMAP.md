# Roadmap

Personal equity research and independent learning come first. Charts support the learning exercises. Day trading and live monitoring are secondary.

Legend: ✅ done · 🔜 next · ⬜ planned. Acceptance criteria are what "done" means; each needs a test or a
recorded manual check.

## ✅ M0: Research pipeline (before this work)

Five-agent evidence-cited research report; Next.js report UI; CLI scripts.
Kept intact: behaviour, saved reports in `outputs/`, `Run Details` format.

## ✅ M1: Market data, charts, safe replay

- Provider interface + Yahoo; SQLite cache; complete-candle rule; gap-only fetches; weekly full refresh.
- Replay sessions with a server-side cursor; causal indicators (SMA, EMA) on revealed bars only.
- Central LLM config; per-agent token/cost ledger; soft monthly budget.
- Local FastAPI; `/markets` page; Ruff, Pyright, pytest.

Acceptance (met):
- No API response contains a candle after the replay cursor (tests + browser check).
- Forming candle never stored or returned; DST and weekend handling tested.
- Second request for the same range makes no provider call; extending the range fetches only the gap.
- Provider failure falls back to the next provider; caches stay separate.
- Research run records ledger rows; budget refuses new runs when reached; unpriced models flagged.
- Saved reports still render.

## ✅ M1.1: Learning-first redesign and docs

- Light editorial design system (tokens, serif display, hairlines); home page with an original replay illustration.
- `/markets` defaults to Replay, three real historical examples, "Latest (delayed)" labelled accurately.
- ESLint added; query-plan test; AGENTS.md, CLAUDE.md, README and docs/.

Acceptance (met): `pytest`, `ruff`, `pyright`, `npm run lint`, `typecheck`, `build` pass; UI inspected in a browser
at desktop and 390 px; no fake metrics or non-functional controls.

## M1.2 · Equity research and learning workspace

- Six lessons with exercises, original explanations, references and persistent progress.
- Local searchable library, private trading opinions and delayed outcome checks.
- Structured Socratic tutor with per-question consent and optional financial context.
- Offline acceptance fixtures in `tests/test_study.py` cover ranking, extraction, grounding and privacy.

## ⬜ M2: Practice trades inside replay

Goal: act on what you see, then learn from it.

- Buy/sell/close during a replay. Fills at the **next candle's open** (never the visible close). Fixed commission and
  slippage from config. Long and flat only (no leverage, no shorting) in v1.
- Tables: `practice_trades` (session, side, qty, fill ts/price, fees), `journal_entries` (trade or session, reason,
  confidence, note). Python computes P&L, running equity, drawdown.
- UI: trade buttons next to replay controls, position and P&L line, a note box per trade, end-of-replay summary.

Acceptance:
- A fill uses data the user has not yet seen only as the fill price of the next candle, and that candle is revealed
  at the moment of fill (test).
- Equity and P&L match a hand-computed fixture to the cent.
- Notes persist across reload; a restarted replay starts a new account.
- No LLM calls in this milestone.

## ⬜ M3: Deterministic backtesting

Spec: [STRATEGIES.md](STRATEGIES.md). Engine over cached bars, same fill model as M2, three starter strategies
(SMA crossover, RSI mean reversion, Donchian breakout), metrics, benchmark vs buy-and-hold, chart overlay of trades.

Acceptance:
- Same inputs ⇒ byte-identical results (test).
- Strategies receive a `ReplayView` only; a test that mutates future bars leaves earlier decisions unchanged.
- Metrics match hand-computed fixtures; zero-trade and one-trade edge cases handled.
- `/backtest` page: parameters, equity curve vs benchmark, trade list, honest "in-sample" labelling.

## ⬜ M4: AI explanations and trade reviews

- "Explain this chart/trade/metric": Python gathers facts (position, P&L, indicator values at the time, what
  happened next *after the trade is closed*), one LLM call turns them into a short review. The model never
  computes numbers and never sees candles after the review point of an open replay.
- Reuse the `tutor` role in `llm/config.py`; every call lands in the ledger; reviews cached by input hash; context
  capped; cheap model by default.

Acceptance:
- ≤ 1 LLM call per review; token cap enforced; second request for the same review costs 0.
- Prompt-building test proves no post-cursor data in an open replay.
- Budget check applies; usage shown in the nav estimate.

## ⬜ M5: Progress and lessons

Journal search, tags, recurring mistakes across trades (counts computed in SQL), per-concept practice log,
simple progress view (trades reviewed, lessons recorded). No scores invented by an LLM.

Acceptance: every number on the page is a SQL aggregate with a test; empty states are honest.

## ⬜ M6: Agentic strategy experiments

An agent proposes parameter sets or rule variants as structured output; Python runs backtests with train/test
split and walk-forward; the agent summarises results and failure modes. Hard caps on iterations and tokens per
experiment; results labelled with in-sample vs out-of-sample.

Acceptance: an experiment cannot exceed its call/token cap; the agent cannot read data outside the allowed window;
every reported metric comes from the engine.

## ⬜ M7: Secondary

- Live paper trading against delayed quotes (same engine and fills).
- Second market data provider (free tier) behind the existing interface.
- Local model provider (OpenAI-compatible endpoint) behind `llm/config.py`.
- Holiday/early-close calendar; non-US sessions.
- Pyright coverage for the original agents/data modules.

## Standing constraints

Free infrastructure, local first, ~$5/month, no look-ahead, deterministic maths in Python, nothing committed
without approval.
