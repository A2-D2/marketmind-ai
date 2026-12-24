// Original illustration of the core idea: history is revealed up to a cursor, the rest stays hidden.
// Synthetic, seeded data (not a real instrument); drawn as print-style candles (hollow = up, solid = down).
// Server component: no JS shipped. Candles fade in once, left to right.

const W = 640;
const H = 400;
const LEFT = 16;
const RIGHT = 624;
const TOP = 56;
const BOTTOM = 360;
const BARS = 44;
const CURSOR = 29; // index of the last revealed candle
const SMA_PERIOD = 8;

interface Candle {
  open: number;
  high: number;
  low: number;
  close: number;
}

function makeCandles(): Candle[] {
  let seed = 11;
  const rand = () => {
    seed = (seed * 1664525 + 1013904223) % 4294967296;
    return seed / 4294967296;
  };
  const out: Candle[] = [];
  let prev = 100;
  for (let i = 0; i < BARS; i++) {
    const drift = i < 20 ? 0.45 : i < 34 ? -0.35 : 0.1; // rise, pull back, then stay hidden
    const close = prev + (rand() - 0.5) * 4.2 + drift;
    out.push({
      open: prev,
      close,
      high: Math.max(prev, close) + rand() * 1.8,
      low: Math.min(prev, close) - rand() * 1.8,
    });
    prev = close;
  }
  return out;
}

export default function ReplayVisual() {
  const candles = makeCandles();
  const lo = Math.min(...candles.map((c) => c.low));
  const hi = Math.max(...candles.map((c) => c.high));
  const y = (v: number) => BOTTOM - ((v - lo) / (hi - lo)) * (BOTTOM - TOP);
  const step = (RIGHT - LEFT) / BARS;
  const x = (i: number) => LEFT + step * (i + 0.5);
  const cursorX = x(CURSOR) + step / 2;

  const sma: string[] = [];
  for (let i = SMA_PERIOD - 1; i <= CURSOR; i++) {
    const avg = candles.slice(i - SMA_PERIOD + 1, i + 1).reduce((s, c) => s + c.close, 0) / SMA_PERIOD;
    sma.push(`${sma.length ? "L" : "M"}${x(i).toFixed(1)} ${y(avg).toFixed(1)}`);
  }

  return (
    <figure className="w-full">
      <svg
        viewBox={`0 0 ${W} ${H}`}
        role="img"
        aria-label="Illustration: a candlestick chart revealed up to a cursor. Candles to the right of the cursor are hidden."
        className="h-auto w-full"
      >
        <defs>
          <pattern id="unrevealed" width="7" height="7" patternUnits="userSpaceOnUse" patternTransform="rotate(45)">
            <line x1="0" y1="0" x2="0" y2="7" className="stroke-line" strokeWidth="1" />
          </pattern>
        </defs>

        {[0.2, 0.5, 0.8].map((f) => (
          <line key={f} x1={LEFT} x2={RIGHT} y1={TOP + (BOTTOM - TOP) * f} y2={TOP + (BOTTOM - TOP) * f} className="stroke-line" strokeWidth="0.75" />
        ))}

        {/* Hidden future */}
        <rect x={cursorX} y={TOP - 24} width={RIGHT - cursorX} height={BOTTOM - TOP + 48} fill="url(#unrevealed)" opacity="0.8" />

        {/* Revealed candles */}
        {candles.slice(0, CURSOR + 1).map((c, i) => {
          const up = c.close >= c.open;
          const top = y(Math.max(c.open, c.close));
          const h = Math.max(Math.abs(y(c.open) - y(c.close)), 1.5);
          return (
            <g key={i} className="fade-in" style={{ animationDelay: `${i * 22}ms` }}>
              <line x1={x(i)} x2={x(i)} y1={y(c.high)} y2={y(c.low)} className="stroke-fg" strokeWidth="1" />
              <rect x={x(i) - step * 0.32} y={top} width={step * 0.64} height={h} className={up ? "fill-bg stroke-fg" : "fill-fg stroke-fg"} strokeWidth="1" />
            </g>
          );
        })}

        {/* Indicator: computed only from revealed candles */}
        <path d={sma.join(" ")} fill="none" className="fade-in stroke-accent" strokeWidth="1.75" style={{ animationDelay: "700ms" }} />

        {/* Cursor */}
        <g className="fade-in" style={{ animationDelay: "900ms" }}>
          <line x1={cursorX} x2={cursorX} y1={TOP - 24} y2={BOTTOM + 24} className="stroke-accent" strokeWidth="1.25" />
          <circle cx={cursorX} cy={y(candles[CURSOR].close)} r="3.5" className="fill-accent" />
          <text x={cursorX - 8} y={TOP - 32} textAnchor="end" className="fill-fg font-mono" style={{ fontSize: 11, letterSpacing: "0.06em" }}>
            YOU ARE HERE
          </text>
          <text x={cursorX + 10} y={TOP - 32} className="fill-faint font-mono" style={{ fontSize: 11, letterSpacing: "0.06em" }}>
            NOT YET REVEALED
          </text>
        </g>
      </svg>
      <figcaption className="mt-3 font-mono text-[11px] uppercase tracking-[0.08em] text-faint">
        Illustration · synthetic data · 8-candle average uses revealed candles only
      </figcaption>
    </figure>
  );
}
