# MarketMind

A personal, AI-assisted trading **learning and research** environment. Replay real market history one candle at a
time, read evidence-cited company research, and (next) test strategies and review your own trades.
It is not a TradingView or broker replacement, it does no trade execution, and it gives no price predictions.
Not financial advice.

Runs locally on free infrastructure; the only running cost is LLM calls (target about $5/month).

## What works today

| Area | Status |
|---|---|
| Replay: step through real candles; nothing after the cursor ever leaves the server | ✅ `/markets` |
| Candles with SMA/EMA (computed by Python on revealed candles only) | ✅ |
| Latest candles, delayed (Yahoo Finance, held back 20 min, complete candles only) | ✅ secondary |
| Company research: 5 agents (financials, SEC 10-K, market/comps, analyst, writer), every claim cited | ✅ `/research` |
| LLM usage ledger with per-run estimated cost and a soft monthly budget | ✅ |
| Practice trades in replay, backtesting, AI trade review, progress tracking | planned, see [docs/ROADMAP.md](docs/ROADMAP.md) |

## Research pipeline

The five agents combine yfinance financials, SEC EDGAR filings and Tavily research.
Python handles calculations, peer verification and citation checks. The agents interpret
the evidence and write up the thesis, risks and open questions. The research workspace
includes an architecture view and shows progress while a report runs.

## Setup

Needs Python 3.12 and Node 20+.

```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
cp .env.example .env          # keys are only needed for research runs
cd frontend && npm install
```

## Run

Two terminals from the repo root:

```bash
.venv/bin/uvicorn marketmind.api.app:app --app-dir src --host 127.0.0.1 --port 8765   # Python API
cd frontend && npm run dev                                                            # http://localhost:3000
```

Replay and charts need no API keys. A live research run needs `OPENAI_API_KEY`, `TAVILY_API_KEY` and
`EDGAR_IDENTITY` in `.env`, calls paid services (about $0.04 and 3 Tavily searches per run, estimated), and takes
about 2 minutes. Saved reports in `outputs/` open without any keys.

CLI: `python scripts/run_full_research.py MU` (also `run_filings_agent.py`, `run_market_agent.py`, ...).

## Check

```bash
.venv/bin/pytest && .venv/bin/ruff check . && .venv/bin/pyright
cd frontend && npm run lint && npm run typecheck && npm test && npm run build
```

## Configuration (`.env`, see `.env.example`)

| Variable | Default | Meaning |
|---|---|---|
| `OPENAI_MODEL`, `MARKETMIND_MODEL_<RESEARCH\|ANALYST\|WRITER>` | `gpt-4.1-mini` | model per role |
| `MARKETMIND_MONTHLY_BUDGET_USD` | `5` | soft budget on logged **estimates**; `0` disables |
| `MARKETMIND_DATA_PROVIDERS` | `yahoo` | provider fallback order |
| `MARKETMIND_DB` | `data/marketmind.db` | SQLite file |
| `MARKETMIND_API_URL` | `http://127.0.0.1:8765` | Python API used by the Next proxy |

The budget is an estimate-based check before a research run starts. It is **not** a guaranteed spending limit
(it cannot see other machines, keys or non-LLM costs). Set a hard limit in the OpenAI dashboard if you need one.

## Data and honesty notes

- Market data is Yahoo Finance via yfinance: free, unofficial and delayed. It is for learning, not live trading.
- Only complete candles are shown. Holidays and early closes are not modelled.
- Missing fields are `None`, never guessed. Research reports cite sources by id.

## Docs

- [AGENTS.md](AGENTS.md): shared engineering instructions (also used by AI coding agents; `CLAUDE.md` points to it)
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md): components, data flow, schema, design system, decisions
- [docs/ROADMAP.md](docs/ROADMAP.md): milestones, status, acceptance criteria
- [docs/STRATEGIES.md](docs/STRATEGIES.md): backtesting and strategy design (not yet built)
