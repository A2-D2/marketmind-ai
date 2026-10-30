# MarketMind

**Multi-agent equity research platform | Python · OpenAI Agents SDK · Next.js**

MarketMind turns a stock ticker into an evidence-backed equity research report, combining financial data, SEC filings, market developments and comparable-company analysis.

Built as an Agentic AI capstone project, it separates **AI reasoning from deterministic data retrieval and validation** to produce more transparent, traceable research.

## Features

- **Five specialised agents** for financial research, SEC filings, market/comps, investment analysis and report writing.
- **Live data integration** using yfinance, SEC EDGAR and Tavily.
- **Evidence-grounded research** with source citations, peer verification and corrective retries.
- **Investment thesis generation** covering bull/bear arguments, risks and a BUY/HOLD/SELL research signal.
- **Interactive Next.js dashboard** with live pipeline progress, research reports and architecture visualisation.

## Architecture

```text
                  Stock Ticker
                       │
         ┌─────────────┼─────────────┐
         ▼             ▼             ▼
     Financial       Filings      Market/Comps
      Research       Research       Research
         │             │             │
         └─────────────┼─────────────┘
                       ▼
              Python Validation
                       │
                       ▼
                 Analyst Agent
                       │
                       ▼
                  Writer Agent
                       │
                       ▼
                 Research Report
```

**Design principle:** Python handles calculations, data retrieval and verification. AI agents handle interpretation, evidence assessment and synthesis.

## Tech Stack

| | |
|---|---|
| **Backend & Agents** | Python, OpenAI Agents SDK, Pydantic |
| **Data Sources** | yfinance, SEC EDGAR (edgartools), Tavily |
| **Frontend** | Next.js, TypeScript, Tailwind CSS |

## Quick Start

```bash
# Backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
```

Configure `OPENAI_API_KEY`, `TAVILY_API_KEY` and `EDGAR_IDENTITY` in `.env`.

```bash
# Run equity research
python scripts/run_full_research.py MU

# Start dashboard
cd frontend
npm install
npm run dev
```

Open **http://localhost:3000**.

Best suited to US-listed equities with SEC filings; MU, AAPL and NVDA are example test tickers.

## Challenges & Improvements

Early testing exposed unsupported claims, weak peer selections and incorrect source references. These were addressed through **source-grounding checks, ticker validation, deterministic financial calculations and corrective agent retries**.

## What's Next — Thesis Evolution

The planned differentiating feature is **Thesis Evolution**: tracking how an investment thesis changes over time as new evidence emerges, distinguishing between supporting, challenging and unresolved developments.

Further improvements include stronger peer ranking, lower token usage, caching and automated evaluation.

---

*Educational research prototype. Not financial advice. No trading execution or price prediction.*
