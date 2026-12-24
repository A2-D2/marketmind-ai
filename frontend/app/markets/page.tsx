"use client";

import { useCallback, useEffect, useRef, useState, type ButtonHTMLAttributes } from "react";
import PriceChart, { type Candle, type IndicatorLine } from "@/components/PriceChart";
import { EXAMPLES } from "@/lib/examples";

const INTERVALS = [
  { v: "5m", label: "5m" },
  { v: "15m", label: "15m" },
  { v: "1h", label: "1h" },
  { v: "1d", label: "1d" },
];
const MODES = [
  { v: "replay", label: "Replay" },
  { v: "live", label: "Latest (delayed)" },
] as const;
const PRESETS = [
  { id: "sma:20", label: "SMA 20" },
  { id: "sma:50", label: "SMA 50" },
  { id: "ema:20", label: "EMA 20" },
];
// Earliest replay start per interval, in days back (null = unlimited): the provider's limit
// (55/55/700) minus the replay context the API loads before the start (6/15/60), minus a day or two
// for timezones.
const LOOKBACK_DAYS: Record<string, number | null> = { "5m": 47, "15m": 38, "1h": 638, "1d": null };
const DEFAULT_REPLAY_DAYS: Record<string, number> = { "5m": 14, "15m": 14, "1h": 30, "1d": 180 };
const SYMBOL_RE = /^[A-Z0-9][A-Z0-9.\-^=]{0,11}$/;
const REPLAY_WINDOW = 150; // bars shown after a replay (re)start

type Mode = (typeof MODES)[number]["v"];

interface BarsResponse {
  provider: string;
  timezone: string;
  delay_seconds: number;
  regular_hours: boolean | null;
  bars: Candle[];
  indicators: IndicatorLine[];
}
interface ReplayResponse {
  session_id: string;
  timezone: string;
  bars: Candle[];
  indicators: IndicatorLine[];
  revealed: number;
  done: boolean;
}
interface ReplayParams {
  symbol: string;
  interval: string;
  start: string;
}

async function api<T>(path: string, json?: unknown, signal?: AbortSignal): Promise<T> {
  const res = await fetch(`/api/py/${path}`, {
    method: json === undefined ? "GET" : "POST",
    headers: { "Content-Type": "application/json" },
    body: json === undefined ? undefined : JSON.stringify(json),
    signal,
  });
  const body = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(typeof body.detail === "string" ? body.detail : `Request failed (${res.status}).`);
  }
  return body as T;
}

function isoDaysAgo(days: number) {
  const d = new Date();
  d.setDate(d.getDate() - days);
  return d.toISOString().slice(0, 10);
}

/** "As of" label: daily bars carry a date string, intraday bars a UTC epoch shown in the exchange timezone. */
function asOf(t: string | number, tz: string) {
  if (typeof t === "string") return t;
  return new Intl.DateTimeFormat("en-US", { timeZone: tz, dateStyle: "medium", timeStyle: "short" }).format(t * 1000);
}

const toSpec = (id: string) => {
  const [kind, period] = id.split(":");
  return { kind, period: Number(period) };
};

/** Underlined text tabs: the one selection control used across the page. */
function Tabs<T extends string>({
  value,
  options,
  onChange,
  label,
}: {
  value: T;
  options: readonly { v: T; label: string }[];
  onChange: (v: T) => void;
  label: string;
}) {
  return (
    <div role="group" aria-label={label} className="flex items-center gap-5">
      {options.map((o) => (
        <button
          key={o.v}
          type="button"
          onClick={() => onChange(o.v)}
          aria-pressed={value === o.v}
          className={`border-b py-1 text-[14px] transition-colors ${
            value === o.v ? "border-fg text-fg" : "border-transparent text-muted hover:text-fg"
          }`}
        >
          {o.label}
        </button>
      ))}
    </div>
  );
}

function Btn({ primary = false, className = "", ...rest }: ButtonHTMLAttributes<HTMLButtonElement> & { primary?: boolean }) {
  return (
    <button
      type="button"
      {...rest}
      className={`h-8 rounded-md border px-3.5 text-[13px] transition-colors disabled:cursor-not-allowed disabled:opacity-40 ${
        primary
          ? "border-fg bg-fg text-bg hover:bg-accent hover:border-accent"
          : "border-line text-fg hover:bg-panel disabled:hover:bg-transparent"
      } ${className}`}
    />
  );
}

export default function Markets() {
  const [input, setInput] = useState("SPY");
  const [symbol, setSymbol] = useState("SPY");
  const [interval, setIntervalV] = useState("1d");
  const [mode, setMode] = useState<Mode>("replay");
  const [inds, setInds] = useState<string[]>(["sma:20"]);

  const [candles, setCandles] = useState<Candle[]>([]);
  const [lines, setLines] = useState<IndicatorLine[]>([]);
  const [tz, setTz] = useState("America/New_York");
  const [meta, setMeta] = useState<BarsResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [startDate, setStartDate] = useState(isoDaysAgo(DEFAULT_REPLAY_DAYS["1d"]));
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [done, setDone] = useState(false);
  const [playing, setPlaying] = useState(false);
  const [speed, setSpeed] = useState(1);

  // Refs mirror state that async callbacks (autoplay, step) must read without going stale.
  // They are only written from event handlers, never during render.
  const indsRef = useRef(inds);
  const sessionRef = useRef<string | null>(null);
  const latestCtrl = useRef<AbortController | null>(null);
  const busy = useRef(false);

  useEffect(() => () => latestCtrl.current?.abort(), []);

  const resetReplay = useCallback(() => {
    sessionRef.current = null;
    setSessionId(null);
    setDone(false);
    setPlaying(false);
  }, []);

  function clearChart() {
    setCandles([]);
    setLines([]);
    setMeta(null);
    setError(null);
  }

  // Latest mode: load delayed candles. Called from handlers when symbol, interval, mode or indicators change.
  function loadLatest(p: { symbol: string; interval: string; inds: string[] }) {
    latestCtrl.current?.abort();
    const ctrl = new AbortController();
    latestCtrl.current = ctrl;
    setLoading(true);
    setError(null);
    const q = new URLSearchParams({ symbol: p.symbol, interval: p.interval });
    p.inds.forEach((i) => q.append("ind", i));
    api<BarsResponse>(`bars?${q}`, undefined, ctrl.signal)
      .then((r) => {
        setCandles(r.bars);
        setLines(r.indicators);
        setTz(r.timezone);
        setMeta(r);
      })
      .catch((e: Error) => {
        if (e.name !== "AbortError") {
          setError(e.message);
          setCandles([]);
          setLines([]);
        }
      })
      .finally(() => !ctrl.signal.aborted && setLoading(false));
  }

  function changeMode(m: Mode) {
    if (m === mode) return;
    resetReplay();
    clearChart();
    setMode(m);
    if (m === "live") {
      loadLatest({ symbol, interval, inds });
    } else {
      latestCtrl.current?.abort();
      setLoading(false);
    }
  }

  function changeInterval(v: string) {
    resetReplay();
    setStartDate(isoDaysAgo(DEFAULT_REPLAY_DAYS[v]));
    setIntervalV(v);
    if (mode === "live") loadLatest({ symbol, interval: v, inds });
    else clearChart();
  }

  function submitSymbol() {
    const s = input.trim().toUpperCase();
    if (!SYMBOL_RE.test(s)) {
      setError("Enter a valid ticker, e.g. MU or BRK.B");
      return;
    }
    resetReplay();
    setSymbol(s);
    if (mode === "live") loadLatest({ symbol: s, interval, inds });
    else clearChart();
  }

  function toggleIndicator(id: string) {
    const next = inds.includes(id) ? inds.filter((x) => x !== id) : [...inds, id];
    indsRef.current = next;
    setInds(next);
    if (mode === "live") loadLatest({ symbol, interval, inds: next });
    else if (sessionRef.current) void step(0); // refresh lines without moving the cursor
  }

  async function startReplay(p: ReplayParams = { symbol, interval, start: startDate }) {
    resetReplay();
    setLoading(true);
    setError(null);
    try {
      const r = await api<ReplayResponse>("replay", {
        symbol: p.symbol,
        interval: p.interval,
        start: p.start,
        indicators: indsRef.current.map(toSpec),
      });
      setCandles(r.bars);
      setLines(r.indicators);
      setTz(r.timezone);
      sessionRef.current = r.session_id;
      setSessionId(r.session_id);
    } catch (e) {
      clearChart(); // also resets the error, so set it afterwards
      setError((e as Error).message);
    } finally {
      setLoading(false);
    }
  }

  function startExample(symbolV: string, start: string) {
    setInput(symbolV);
    setSymbol(symbolV);
    setIntervalV("1d");
    setStartDate(start);
    void startReplay({ symbol: symbolV, interval: "1d", start });
  }

  // Reveal n more candles (n = 0 only refreshes indicators). Returns true when replay is over.
  const step = useCallback(async (n: number): Promise<boolean> => {
    const id = sessionRef.current;
    if (!id || busy.current) return false;
    busy.current = true;
    try {
      const r = await api<ReplayResponse>(`replay/${id}/step`, { n, indicators: indsRef.current.map(toSpec) });
      if (sessionRef.current !== id) return true; // replay was restarted meanwhile
      if (r.bars.length) setCandles((c) => [...c, ...r.bars]);
      setLines(r.indicators);
      setDone(r.done);
      return r.done;
    } catch (e) {
      setError((e as Error).message);
      setPlaying(false);
      return true;
    } finally {
      busy.current = false;
    }
  }, []);

  // Autoplay: one request at a time, paced by the chosen speed.
  useEffect(() => {
    if (!playing || !sessionId) return;
    let cancelled = false;
    let timer: ReturnType<typeof setTimeout>;
    const tick = async () => {
      const finished = await step(1);
      if (cancelled) return;
      if (finished) setPlaying(false);
      else timer = setTimeout(tick, 1000 / speed);
    };
    timer = setTimeout(tick, 1000 / speed);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [playing, speed, sessionId, step]);

  const lookback = LOOKBACK_DAYS[interval];
  const minDate = lookback ? isoDaysAgo(lookback) : undefined;
  const last = candles[candles.length - 1];
  const replayIdle = mode === "replay" && !sessionId;

  return (
    <main className="mx-auto w-full max-w-[1400px] px-4 py-8 sm:px-8">
      <p className="eyebrow">Markets</p>
      <h1 className="display mt-2 text-[34px] sm:text-[44px]">
        {mode === "replay" ? "Replay history, one candle at a time." : "Latest candles, delayed."}
      </h1>

      <div className="mt-8 flex flex-wrap items-center gap-x-8 gap-y-3 border-t border-line pt-4">
        <form
          className="flex items-center gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            submitSymbol();
          }}
        >
          <input
            aria-label="Ticker"
            value={input}
            onChange={(e) => setInput(e.target.value.toUpperCase())}
            maxLength={12}
            spellCheck={false}
            className="h-8 w-24 rounded-md border border-line bg-transparent px-2.5 font-mono text-[14px] tracking-wide text-fg transition-colors placeholder:text-faint hover:border-faint focus:border-fg"
          />
          <Btn type="submit">Set</Btn>
        </form>
        <Tabs label="Interval" value={interval} options={INTERVALS} onChange={changeInterval} />
        <Tabs label="Mode" value={mode} options={MODES} onChange={changeMode} />
        <div className="flex items-center gap-4" role="group" aria-label="Indicators">
          {PRESETS.map((p) => {
            const on = inds.includes(p.id);
            return (
              <button
                key={p.id}
                type="button"
                aria-pressed={on}
                onClick={() => toggleIndicator(p.id)}
                className={`flex items-center gap-1.5 font-mono text-[12px] transition-colors ${on ? "text-fg" : "text-faint hover:text-fg"}`}
              >
                <span className={`h-2 w-2 rounded-full border ${on ? "border-accent bg-accent" : "border-faint"}`} />
                {p.label}
              </button>
            );
          })}
        </div>
      </div>

      {mode === "replay" && (
        <div className="fade-in mt-4 flex flex-wrap items-center gap-2">
          <label className="flex items-center gap-2 text-[13px] text-muted">
            Start at
            <input
              type="date"
              value={startDate}
              min={minDate}
              max={isoDaysAgo(2)}
              onChange={(e) => setStartDate(e.target.value)}
              className="h-8 rounded-md border border-line bg-transparent px-2 text-[13px] text-fg transition-colors hover:border-faint focus:border-fg"
            />
          </label>
          <Btn primary onClick={() => void startReplay()} disabled={loading || !startDate}>
            {sessionId ? "Restart" : "Start replay"}
          </Btn>
          {sessionId && (
            <>
              <span className="mx-2 h-5 w-px bg-line" />
              <Btn onClick={() => void step(1)} disabled={done || playing}>
                Next candle
              </Btn>
              <Btn onClick={() => void step(5)} disabled={done || playing}>
                +5
              </Btn>
              <Btn onClick={() => setPlaying((p) => !p)} disabled={done} className="w-16">
                {playing ? "Pause" : "Play"}
              </Btn>
              <Btn onClick={() => setSpeed((s) => (s === 1 ? 4 : 1))} aria-label="Playback speed" className="w-12 font-mono">
                {speed}×
              </Btn>
              {done && <span className="text-[13px] text-faint">End of available data</span>}
            </>
          )}
        </div>
      )}

      {error && (
        <p role="alert" className="fade-in mt-4 text-[13px] text-down">
          {error}
        </p>
      )}

      <div className="relative mt-4 h-[calc(100vh-22rem)] min-h-[380px] border-y border-line">
        <div className={`isolate h-full transition-opacity duration-200 ${loading ? "opacity-50" : "opacity-100"}`}>
          <PriceChart
            candles={candles}
            lines={lines}
            tz={tz}
            interval={interval}
            focusBars={mode === "replay" ? REPLAY_WINDOW : 0}
          />
        </div>

        {replayIdle && !loading && (
          <div className="fade-in absolute inset-0 z-10 overflow-auto bg-bg px-1 py-6 sm:px-6">
            <p className="eyebrow">Examples</p>
            <h2 className="display mt-2 text-[26px]">Start from a moment in history</h2>
            <p className="mt-2 max-w-xl text-[14px] text-muted">
              Candles after the start stay hidden until you step forward. Or choose any symbol and start date above.
            </p>
            <ol className="mt-6 max-w-2xl divide-y divide-line border-y border-line">
              {EXAMPLES.map((ex, i) => (
                <li key={ex.symbol + ex.start}>
                  <button
                    type="button"
                    onClick={() => startExample(ex.symbol, ex.start)}
                    className="group grid w-full grid-cols-[2.5rem_1fr_auto] items-baseline gap-x-4 py-4 text-left"
                  >
                    <span className="font-mono text-[12px] text-faint">{String(i + 1).padStart(2, "0")}</span>
                    <span>
                      <span className="block text-[16px] text-fg group-hover:text-accent">{ex.title}</span>
                      <span className="mt-1 block text-[13px] text-muted">{ex.note}</span>
                    </span>
                    <span className="font-mono text-[12px] text-faint">
                      {ex.symbol} · {ex.start}
                    </span>
                  </button>
                </li>
              ))}
            </ol>
          </div>
        )}
        {mode === "live" && !loading && !error && candles.length === 0 && (
          <p className="pointer-events-none absolute inset-0 flex items-center justify-center text-[13px] text-muted">
            No candles for {symbol} at this interval.
          </p>
        )}
      </div>

      <p className="mt-3 text-[12px] text-faint">
        {mode === "live" && meta && (
          <>
            {meta.provider === "yahoo" ? "Yahoo Finance" : meta.provider}, delayed: candles are held back{" "}
            {Math.round(meta.delay_seconds / 60)} min and only complete candles are shown. Not for live trading.
            {meta.regular_hours !== null && (
              <span title="Approximate: weekday hours, holidays not modelled"> Market {meta.regular_hours ? "open" : "closed"} (approx.).</span>
            )}
          </>
        )}
        {mode === "replay" && sessionId && last && (
          <>
            Historical data, complete candles only. You are seeing everything up to {asOf(last.time, tz)} and nothing after.
          </>
        )}
      </p>
    </main>
  );
}
