// Real historical starting points for replay. Dates only: nothing here is computed or predicted.
export interface Example {
  symbol: string;
  start: string; // YYYY-MM-DD, daily bars
  title: string;
  note: string;
}

export const EXAMPLES: Example[] = [
  {
    symbol: "SPY",
    start: "2020-02-14",
    title: "A calm market, then a fast drawdown",
    note: "Starts days before the 2020 peak. Watch how the trend breaks and how volume changes.",
  },
  {
    symbol: "SPY",
    start: "2022-01-03",
    title: "A long rally becomes a bear market",
    note: "Starts at the January 2022 high. See how rallies fail inside a downtrend.",
  },
  {
    symbol: "NVDA",
    start: "2022-10-03",
    title: "Basing near a low",
    note: "Starts near the 2022 low. Compare the first recovery candles with the moving averages.",
  },
];
