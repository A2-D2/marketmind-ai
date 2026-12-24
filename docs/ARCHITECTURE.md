# Architecture

Status as of this commit. "Implemented" means covered by code and tests in this repo; everything else is in
[ROADMAP.md](ROADMAP.md).

## Overview

Everything runs locally. Two processes, one SQLite file, no paid infrastructure.

```
Browser ── Next.js 16 (UI, design tokens, /api proxy)
              ├─ POST /api/research  → spawns scripts/run_full_research.py   (research pipeline, paid LLM)
              ├─ GET  /api/report    → reads outputs/<TICKER>_report.md
              └─ /api/py/*           → allowlisted proxy → http://127.0.0.1:8765
                                          FastAPI (src/marketmind/api/app.py)
                                            ├─ marketdata/  providers → SQLite bar cache → replay
                                            ├─ llm/         model config, price table, usage ledger
                                            └─ db.py        data/marketmind.db (gitignored)
```

Why these choices:

- **A long-lived Python API** (not a subprocess per request): replay needs a fast, stateful process that owns the
  "no future candles" rule. The research pipeline is still a subprocess; it is slow, paid, and works.
- **SQLite via stdlib `sqlite3`**: one file, zero cost, no ORM. Queries are few and explicit.
- **FastAPI + uvicorn**: smallest typed HTTP layer for the Python side. Bound to 127.0.0.1.
- **lightweight-charts** (Apache-2.0, ~45 KB): canvas candlesticks with panes; the only UI dependency added.
- **No state library, no CSS-in-JS, no font download**: React state, Tailwind v4 tokens, system fonts.

## Market data

Code: `src/marketmind/marketdata/`

| File | Responsibility |
|---|---|
| `models.py` | `Bar`, `FetchResult`, errors, interval table (`5m 15m 1h 1d`) |
| `provider.py` | `MarketDataProvider` protocol + `configured_providers()` (env `MARKETMIND_DATA_PROVIDERS`, fallback order) |
| `yahoo.py` | yfinance provider. `delay_seconds=1200`. Lookback caps: 5m/15m 55 d, 1h 700 d, 1d unlimited |
| `sessions.py` | timestamps, session dates, bar completeness, coverage edge, regular hours |
| `store.py` | SQLite bar cache: plain functions over a connection |
| `service.py` | `MarketData`: provider fallback + cache + freshness (`ensure`, `bars`) |
| `indicators.py` | pure causal `sma`, `ema` |
| `replay.py` | `Replay`, `ReplayView`, `Snapshot` |

Adding a provider: implement the protocol in a new module, register it in `provider._registry()`. App code
depends only on `Bar` and `MarketData`.

### Time and sessions

- `Bar.ts` is the UTC epoch second of the bar **start**. Daily bars use exchange-local midnight of the session date.
- A bar is **complete** when `bar_end + provider_delay <= now`. Only complete bars are stored or returned, so a
  forming candle never reaches a chart, indicator or replay.
- Intraday `bar_end = ts + interval`. Daily `bar_end` is the exchange close.
- Modelled: regular hours and 16:00 close for `America/New_York`. Other exchanges are treated conservatively
  (a daily bar completes at local midnight). **Not modelled:** holidays, early closes. The API's `regular_hours`
  flag is therefore approximate and the UI says so.
- DST: local midnight is computed with `zoneinfo`; tested across the March 2026 change.

### Cache and freshness

Key: `(provider, symbol, interval)`; providers never share a cache entry.

- `coverage` holds one contiguous range `[from_ts, to_ts]` per key. All complete bars in it are stored; gaps inside
  mean "no bars exist" (weekends, halts).
- A request fetches only the gaps: older than `from_ts`, or newer than `to_ts`.
- `to_ts` = newest bar start known complete (`latest_complete_start`). Tail refresh runs at most once per 60 s
  (`MIN_REFRESH_S`) and only when a newer complete bar can exist.
- The whole range is re-pulled every 7 days (`FULL_REFRESH_S`) to pick up split/dividend revisions. A revised
  bar older than that can be stale until then (known limitation).
- Fetch first, then replace in one transaction: bars, coverage and the key's replay sessions change together.
- An empty provider answer is a failure, never coverage (yfinance hides network errors). Gap fetches overlap a
  cached bar, so a successful one is never empty. During an outage cached data is kept but the request errors.
- Futures (`=F`) are rejected: their near-24h sessions are not modelled.
- Historical requests (explicit end date) never touch the newest edge.

### Replay and look-ahead protection

`Replay.create` / `Replay.step` (`replay.py`):

1. `create` ensures data is cached, finds the first bar on/after the start date, stores **only a cursor** in
   `replay_sessions` (`cursor_ts`, `end_ts`, `context_from_ts`), and returns bars up to the cursor.
2. `step(id, n)` reads the next `n` bars (`ts > cursor AND ts <= end_ts`, plus one to detect the end), moves the
   cursor, and returns the new bars and the revealed view. `n=0` refreshes indicators without moving.
3. Nothing accepts a client-supplied cursor. `n` is capped at 50. Sessions expire after 7 days, or when their
   cached data is replaced. `step` runs under `BEGIN IMMEDIATE` and checks the current cursor bar first.
4. Indicators and any future agent tool take a `ReplayView`: a frozen dataclass of `(symbol, interval, tz, bars)`
   holding revealed bars only, with no reference to the store or session.
5. A cursor bar is revealed when complete; for daily bars you see that day's close.

Tests: `tests/test_replay.py` asserts that no response (Python or HTTP) contains a bar after the cursor, that
indicators are causal (`f(x[:k]) == f(x)[:k]`), and that a cleared cache ends a session cleanly.

### API

Local FastAPI, no auth (127.0.0.1 only, reached through the Next proxy).

| Route | Purpose |
|---|---|
| `GET /bars?symbol&interval&start&end&ind=sma:20` | complete candles + indicator lines |
| `POST /replay` `{symbol, interval, start, indicators}` | create session, return context bars |
| `POST /replay/{id}/step` `{n, indicators}` | reveal `n` more bars (0 = refresh lines) |
| `GET /llm/usage` | month spend estimate vs soft budget |
| `GET /health` | liveness |

The proxy (`frontend/app/api/py/[...path]/route.ts`) forwards only these method+path pairs to a fixed host.
Symbols are validated server-side (`^[A-Z0-9][A-Z0-9.\-^=]{0,11}$`).

## SQLite schema and indexes

`src/marketmind/db.py`; file `data/marketmind.db` (or `$MARKETMIND_DB`).

| Table | Key / index | Hot queries (verified in `tests/test_query_plans.py`) |
|---|---|---|
| `bars` | PK `(provider, symbol, interval, ts)`, WITHOUT ROWID | range read, last-N (reverse scan), next-N, first-at-or-after: all `SEARCH ... USING PRIMARY KEY` |
| `coverage` | PK `(provider, symbol, interval)` | point lookup |
| `replay_sessions` | PK `id`; index `created_at` | lookup by id; TTL purge by `created_at` |
| `llm_usage` | index `ts` | month sum grouped by feature (`SEARCH ... USING INDEX`) |

No N+1: a replay step is a fixed handful of queries regardless of bar count.

## LLM configuration, cost and budget

Code: `src/marketmind/llm/`, `pipeline.py`.

- `config.get_agent_model(role)` with roles `research | analyst | writer | tutor`. Resolution:
  `MARKETMIND_MODEL_<ROLE>` → `OPENAI_MODEL` → `gpt-4.1-mini`. All five agents use it.
- `MARKETMIND_LLM_PROVIDER` other than `openai` raises `NotImplementedError`: the seam for a future
  OpenAI-compatible local model (not implemented, never silently falls back).
- Every agent call goes through `llm/runner.run_agent`, which stores tokens and **estimated** cost in `llm_usage`
  as soon as the call ends, including failed calls when the SDK reports their usage (connection errors do not).
  Prices live in `ledger.PRICES_PER_MTOK`; unknown models are counted as $0 and flagged `unpriced_models`.
- `MARKETMIND_MONTHLY_BUDGET_USD` (default 5, `0` disables): `check_budget()` refuses to *start* a research run or standalone agent script once
  logged estimated spend this UTC month reaches it.

**The budget is an estimate-based soft check, not a guaranteed spending limit.** It does not see runs from other
machines or API keys, Tavily or other non-LLM costs, or provider price changes, and a run that starts under budget
can finish over it. Cached-input discounts are ignored (estimate leans high). For a hard cap, set a spend limit in
the provider dashboard.

Cost of one research run (measured on the saved MU report, estimate): ~48k input + ~11k output tokens ≈ $0.04
with `gpt-4.1-mini`, plus 3 Tavily searches. LLM calls are per company, not per post.

## Research pipeline (unchanged behaviour)

`pipeline.run_full_research`: Financial → SEC filings → Market/comps → Analyst → Writer, sequential, one corrective
retry per agent, failed research stages recorded and skipped, Python assigns source ids and renders tables and URLs.
Reports are written to `outputs/<TICKER>_report.md` and parsed by `frontend/lib/report.ts`. Run Details lines keep
their format (a test guards it); the estimated cost is an added line.

## Frontend

- Routes: `/` (home), `/markets` (replay + delayed latest candles), `/research` (report UI + architecture view).
- `/markets`: handlers (not effects) drive loading; refs hold values async callbacks need; autoplay is one request
  at a time. Replay is the default mode; "Latest (delayed)" is secondary and labelled with the provider delay.
- Chart: `components/PriceChart.tsx` appends candles with `series.update` during replay (no reload flicker) and
  reads its colours from CSS variables.
- Examples: `lib/examples.ts`, real historical start dates only.

### Design system

Art direction: editorial and calm. Warm paper background, ink text, one moss accent, hairline rules, small radii,
serif display type with tight tracking, mono for data and small labels, generous whitespace. Inspired by the
proportions and hierarchy of a reference landing page (display headline, small mono eyebrow, narrow centred copy,
numbered list with thin rules, tonal section bands) without reusing its artwork, copy, fonts or layout.

Tokens live in `frontend/app/globals.css` (`@theme`): `bg panel panel-2 line fg muted faint accent accent-hover up
down warn`, `font-sans/serif/mono`, `radius-sm/md/lg`, `ease-out`, and utilities `display`, `eyebrow`.
Contrast: `faint` on `bg` ≥ 4.5:1. Motion: a single 220 ms fade for appearing elements and colour transitions;
disabled under `prefers-reduced-motion`. Fonts are system fonts (`ui-serif` gives New York on macOS).

The home page links directly to the curriculum, research reports, library, updates and charts.

### Learning and research

The local `/study` router exposes course, progress, documents, ideas, refresh and tutor endpoints
through the Next proxy. Study writes require same-origin localhost JSON in the proxy. The Python
router rejects browser origins. User source names are plain text.

- Lesson keys identify progress rows. A completed exercise needs a written response.
- Document text is whitespace-normalised and deduplicated by SHA-256. One transaction stores
  metadata and overlapping passages of up to 900 characters in SQLite FTS5. BM25 ranks
  full-text matches with row ID as tie breaker. Lists return 20 rows plus a continuation flag.
- Update identity includes the private source, publication day and original line. The parser uses
  explicit labels and skips ambiguous lines. An absent direction stays unspecified. Levels
  must straddle the entry and agree with any explicit direction before tracking.
  Refresh uses MarketData and a separate daily view, independent of any replay cursor.
  The tutor never queries updates.
- One Agents SDK turn per uncached tutor question, with tracing disabled and at most 150 output
  tokens. Only opted-in excerpts, lesson material, question and optional financial evidence enter
  the prompt. Python resolves evidence and follow-up questions by index. A note needs a body
  match to be shared, appears as unverified text and cannot be the only evidence.
  Overlapping identical requests share successful results in the local API process.
  Cache keys cover the model, instructions and context, plus the local day for company data.
  No AI calls for import, extraction, search, progress or outcome checks.

## Security boundaries

- Python API is localhost-only, unauthenticated by design. Do not expose it; add auth before any deployment.
- The Next proxy allowlists method+path and a fixed upstream (no user-supplied URL is fetched).
- `npm run dev` / `start` bind 127.0.0.1.
- `POST /api/research` (paid) requires a localhost `Host`, a matching `Origin` and a JSON content type, then spawns
  a fixed script with a regex-validated ticker; error text is redacted.

## Known limitations

- One provider (Yahoo, unofficial, delayed). Fallback exists but there is no second provider yet.
- Holidays and early closes are not modelled; non-NY exchanges use conservative daily completion.
- History revisions (splits) refresh weekly.
- Pyright gates only the new modules; the original agents/data code predates it and has type errors.
- Not yet built: backtesting, trades/journal, local models (see ROADMAP).
