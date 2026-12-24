# Strategies and backtesting (design spec)

**Status: not implemented.** This is the contract for milestone M3 (see [ROADMAP.md](ROADMAP.md)). What exists
today: causal `sma` and `ema` in `src/marketmind/marketdata/indicators.py` and `ReplayView`. Update this file when
behaviour is built; delete anything that stops being true.

## Principles

1. **Deterministic.** Same bars + same config ⇒ identical trades and metrics. No randomness; if ever needed, an
   explicit seed in the config.
2. **No look-ahead.** A strategy sees a `ReplayView` ending at the current bar and nothing else.
3. **Python decides and executes. LLMs only explain or propose** (M4, M6). An LLM never produces a number that is
   reported.
4. **Honest evaluation.** Costs included, benchmark shown, in-sample results labelled as such.

## Execution model

- Bars: complete candles from the cache (`MarketData.bars`), one interval per run (daily first).
- At the **close of bar t** the strategy sees bars `≤ t` and returns a target: `long` or `flat`.
- The engine fills the change at the **open of bar t+1**, adjusted by slippage. No same-bar fills.
- Costs per fill: `commission = max(min_fee, bps × notional)`; `slippage_bps` applied against the trader.
  Defaults are explicit config values, never hidden constants.
- Long-only, single symbol, no leverage, whole-share or fractional per config. Cash earns 0.
- A signal on the final bar has no fill and is ignored (reported).
- Open position at the end is marked to the last close and reported as open, not as a closed trade.

## Strategy contract

```python
class Strategy(Protocol):
    name: str
    def target(self, view: ReplayView) -> Literal["long", "flat"]: ...
```

Parameters come from a validated config (`pydantic` model per strategy); invalid params fail before the run.
Warm-up: until enough bars exist for all indicators the strategy returns `flat`.

## Starter strategies

| Strategy | Params | Rule (evaluated at close of bar t) | What it teaches | Typical failure |
|---|---|---|---|---|
| SMA crossover | `fast=20`, `slow=50` | long while `SMA(fast) > SMA(slow)` else flat | trend following, lag | whipsaw in ranges |
| RSI mean reversion | `period=14`, `enter_below=30`, `exit_above=50` | enter long when RSI < `enter_below`; exit when RSI > `exit_above` | buying weakness, risk of catching falling knives | strong trends keep falling |
| Donchian breakout | `entry=55`, `exit=20` | long when close > highest high of previous `entry` bars; flat when close < lowest low of previous `exit` bars | breakouts, trailing exits | false breakouts |

"Previous N bars" excludes the current bar for the channel so the breakout compares against known levels.
RSI uses Wilder smoothing and needs an `rsi` indicator added to `indicators.py` (causal, tested like SMA/EMA).

## Metrics (all computed in Python from the equity curve and trade list)

- **Total return** = `final_equity / initial_equity − 1`.
- **CAGR** = `(final/initial)^(365.25/days) − 1`; reported only when the span ≥ 1 year.
- **Max drawdown** = min over t of `equity_t / max(equity_≤t) − 1`.
- **Sharpe** = `mean(daily_return) / std(daily_return) × √252`, risk-free 0, daily bars only; `None` if fewer than
  30 returns or zero variance.
- **Exposure** = share of bars with a position.
- **Trades, win rate, average win / average loss** from closed trades; `None` (not 0) when there are no trades.
- **Benchmark** = buy-and-hold over the same bars with the same entry fill rule and costs.

## Evaluation guards

- Show in-sample and out-of-sample separately once experiments exist (M6): fixed train/test split by date, then
  walk-forward windows.
- Flag runs with fewer than 20 trades as statistically weak.
- Parameter sweeps report the full grid, not only the best cell.
- Survivorship and adjustment caveats are shown with every result: data is Yahoo, split-adjusted, not
  dividend-adjusted; delisted symbols are absent.

## Tests required for M3

- Determinism: run twice, compare serialised results.
- Look-ahead: mutate bars after bar t; decisions and fills up to t are unchanged.
- Fill timing: a signal at close t fills at open t+1 (fixture with known numbers).
- Metrics: hand-computed fixtures including zero trades, one trade, open position at end, flat price series.
- Config validation: bad parameters rejected before any bar is read.
- Indicators: RSI matches a reference series; causality property test.

## Where an LLM is allowed

- **M4 explain:** receives engine facts (params, metrics, trade list summary) and writes plain-English commentary.
- **M6 propose:** returns structured parameter sets within declared bounds; the engine runs them; the LLM then
  summarises. Per-experiment caps on iterations and tokens; every call is recorded in the cost ledger.
- Never: compute metrics, choose fills, see data past the evaluation window, or edit results.

## Acceptance criteria

See M3 in [ROADMAP.md](ROADMAP.md). Additionally: one command (`pytest`) proves determinism and no look-ahead.
