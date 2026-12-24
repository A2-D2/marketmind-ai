"use client";

// Candlestick + volume + indicator lines (lightweight-charts). Pure display: all numbers
// (including indicators) arrive from the Python API; replay appends bars one by one.
import {
  CandlestickSeries,
  ColorType,
  CrosshairMode,
  HistogramSeries,
  LineSeries,
  TickMarkType,
  createChart,
  type IChartApi,
  type ISeriesApi,
  type Time,
} from "lightweight-charts";
import { useEffect, useRef, useState } from "react";

export type ChartTime = string | number; // "YYYY-MM-DD" (daily) or UTC epoch seconds (intraday)

export interface Candle {
  time: ChartTime;
  open: number;
  high: number;
  low: number;
  close: number;
  volume: number;
}

export interface IndicatorLine {
  id: string;
  points: { time: ChartTime; value: number }[];
}

// Colours come from the CSS design tokens (app/globals.css) so the chart never drifts from the UI.
const SERIES_TOKENS = ["--color-accent", "--color-warn", "--color-muted", "--color-down", "--color-up", "--color-faint"];

function palette() {
  const css = getComputedStyle(document.documentElement);
  const v = (name: string) => css.getPropertyValue(name).trim();
  return {
    up: v("--color-up"),
    down: v("--color-down"),
    text: v("--color-faint"),
    line: v("--color-line"),
    ink: v("--color-fg"),
    series: SERIES_TOKENS.map(v),
  };
}

function withAlpha(hex: string, alpha: number) {
  const n = parseInt(hex.slice(1), 16);
  return `rgba(${(n >> 16) & 255}, ${(n >> 8) & 255}, ${n & 255}, ${alpha})`;
}

function fmt(n: number) {
  return n.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
}

function intl(tz: string, opts: Intl.DateTimeFormatOptions) {
  return new Intl.DateTimeFormat("en-US", { timeZone: tz, ...opts });
}

export default function PriceChart({
  candles,
  lines,
  tz,
  interval,
  focusBars = 0,
}: {
  candles: Candle[];
  lines: IndicatorLine[];
  tz: string;
  interval: string;
  /** If set, show only the newest N bars after a full reload (replay); otherwise fit all. */
  focusBars?: number;
}) {
  const host = useRef<HTMLDivElement>(null);
  const chart = useRef<IChartApi | null>(null);
  const candleSeries = useRef<ISeriesApi<"Candlestick"> | null>(null);
  const volumeSeries = useRef<ISeriesApi<"Histogram"> | null>(null);
  const lineSeries = useRef<Map<string, ISeriesApi<"Line">>>(new Map());
  const shown = useRef<{ n: number; first?: ChartTime; last?: ChartTime }>({ n: 0 });
  const byTime = useRef<Map<ChartTime, Candle>>(new Map());
  const pal = useRef<ReturnType<typeof palette> | null>(null);
  const [hover, setHover] = useState<Candle | null>(null);

  // Create the chart once.
  useEffect(() => {
    if (!host.current) return;
    const colors = palette();
    pal.current = colors;
    const c = createChart(host.current, {
      autoSize: true,
      layout: {
        background: { type: ColorType.Solid, color: "transparent" },
        textColor: colors.text,
        fontFamily: "ui-sans-serif, -apple-system, BlinkMacSystemFont, 'Segoe UI', sans-serif",
        fontSize: 12,
        attributionLogo: false,
        panes: { separatorColor: colors.line, separatorHoverColor: colors.text },
      },
      grid: { vertLines: { color: withAlpha(colors.line, 0.5) }, horzLines: { color: withAlpha(colors.line, 0.5) } },
      rightPriceScale: { borderColor: colors.line },
      timeScale: { borderColor: colors.line, rightOffset: 6 },
      crosshair: {
        mode: CrosshairMode.Normal,
        vertLine: { color: colors.text, labelBackgroundColor: colors.ink },
        horzLine: { color: colors.text, labelBackgroundColor: colors.ink },
      },
    });
    const candlesS = c.addSeries(CandlestickSeries, {
      upColor: colors.up,
      downColor: colors.down,
      borderVisible: false,
      wickUpColor: colors.up,
      wickDownColor: colors.down,
    });
    // Volume lives in its own short pane so the price axis never shows impossible values.
    const vol = c.addSeries(HistogramSeries, { priceFormat: { type: "volume" }, lastValueVisible: false, priceLineVisible: false }, 1);
    c.panes()[1]?.setHeight(90);

    c.subscribeCrosshairMove((p) => setHover(p.time ? (byTime.current.get(p.time as ChartTime) ?? null) : null));
    chart.current = c;
    candleSeries.current = candlesS;
    volumeSeries.current = vol;
    const lines = lineSeries.current;
    return () => {
      c.remove();
      chart.current = candleSeries.current = volumeSeries.current = null;
      lines.clear();
      shown.current = { n: 0 };
    };
  }, []);

  // Time axis/labels in the exchange timezone (the API sends UTC epochs for intraday bars).
  useEffect(() => {
    const date = intl(tz, { month: "short", day: "numeric" });
    const clock = intl(tz, { hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
    chart.current?.applyOptions({
      timeScale: {
        timeVisible: interval !== "1d",
        tickMarkFormatter: (t: Time, type: TickMarkType) => {
          if (typeof t !== "number") return null; // daily: library default
          return type >= TickMarkType.Time ? clock.format(t * 1000) : date.format(t * 1000);
        },
      },
      localization: {
        timeFormatter: (t: Time) =>
          typeof t === "number" ? `${date.format(t * 1000)} ${clock.format(t * 1000)}` : String(t),
      },
    });
  }, [tz, interval]);

  // Candles + volume: append when the series just grew (replay step), else reload.
  useEffect(() => {
    const cs = candleSeries.current;
    const vs = volumeSeries.current;
    if (!cs || !vs) return;
    byTime.current = new Map(candles.map((c) => [c.time, c]));
    const prev = shown.current;
    const volPoint = (c: Candle) => ({ time: c.time as Time, value: c.volume, color: withAlpha(c.close >= c.open ? pal.current!.up : pal.current!.down, 0.35) });
    const extendsPrev =
      prev.n > 0 && candles.length >= prev.n && candles[0]?.time === prev.first && candles[prev.n - 1]?.time === prev.last;
    if (extendsPrev) {
      for (const c of candles.slice(prev.n)) {
        cs.update({ ...c, time: c.time as Time });
        vs.update(volPoint(c));
      }
    } else {
      cs.setData(candles.map((c) => ({ ...c, time: c.time as Time })));
      vs.setData(candles.map(volPoint));
      const ts = chart.current?.timeScale();
      if (focusBars > 0 && candles.length > focusBars) {
        ts?.setVisibleLogicalRange({ from: candles.length - focusBars, to: candles.length + 6 });
      } else {
        ts?.fitContent();
      }
    }
    shown.current = { n: candles.length, first: candles[0]?.time, last: candles[candles.length - 1]?.time };
  }, [candles, focusBars]);

  // Indicator lines: add/remove series by id, replace data.
  useEffect(() => {
    const c = chart.current;
    if (!c) return;
    const map = lineSeries.current;
    const ids = new Set(lines.map((l) => l.id));
    for (const [id, s] of map) {
      if (!ids.has(id)) {
        c.removeSeries(s);
        map.delete(id);
      }
    }
    lines.forEach((l, i) => {
      let s = map.get(l.id);
      if (!s) {
        s = c.addSeries(LineSeries, { color: pal.current!.series[i % SERIES_TOKENS.length], lineWidth: 2, priceLineVisible: false, lastValueVisible: false, crosshairMarkerVisible: false });
        map.set(l.id, s);
      }
      s.setData(l.points.map((p) => ({ time: p.time as Time, value: p.value })));
    });
  }, [lines, candles]);

  const last = candles[candles.length - 1];
  const cur = hover ?? last;
  const idx = cur ? candles.findIndex((c) => c.time === cur.time) : -1;
  const prevClose = idx > 0 ? candles[idx - 1].close : null;
  const chg = cur && prevClose ? ((cur.close - prevClose) / prevClose) * 100 : null;

  return (
    <div className="relative h-full w-full">
      <div ref={host} className="absolute inset-0" />
      {cur && (
        <div className="pointer-events-none absolute left-3 right-16 top-2 flex flex-wrap items-baseline gap-x-3 gap-y-0.5 font-mono text-[12px] text-muted">
          <span>O <b className="font-medium text-fg">{fmt(cur.open)}</b></span>
          <span>H <b className="font-medium text-fg">{fmt(cur.high)}</b></span>
          <span>L <b className="font-medium text-fg">{fmt(cur.low)}</b></span>
          <span>C <b className="font-medium text-fg">{fmt(cur.close)}</b></span>
          {chg !== null && (
            <span className={chg >= 0 ? "text-up" : "text-down"}>
              {chg >= 0 ? "+" : ""}
              {chg.toFixed(2)}%
            </span>
          )}
          <span>Vol <b className="font-medium text-fg">{cur.volume.toLocaleString("en-US")}</b></span>
        </div>
      )}
    </div>
  );
}
