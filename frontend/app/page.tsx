import Link from "next/link";
import ReplayVisual from "@/components/ReplayVisual";

// Status mirrors docs/ROADMAP.md. "Available" rows link to working pages; nothing here is a placeholder control.
const PATH = [
  {
    title: "Replay market history",
    text: "Step through real candles from any past date. The server never sends a candle you have not reached.",
    href: "/markets",
    status: "Available",
  },
  {
    title: "Research a company",
    text: "Five agents read filings, financials and news. Every claim in the report cites a source.",
    href: "/research",
    status: "Available",
  },
  {
    title: "Test a strategy",
    text: "Rule-based backtests that fill on the next candle, so a test cannot peek ahead.",
    status: "Planned",
  },
  {
    title: "Review your trades",
    text: "AI explanations grounded in numbers that Python calculated.",
    status: "Planned",
  },
  {
    title: "Keep a learning journal",
    text: "Record what you tried, what went wrong and what you would change.",
    status: "Planned",
  },
] as const;

export default function Home() {
  return (
    <main>
      <section className="mx-auto grid max-w-[1400px] items-center gap-12 px-4 py-16 sm:px-8 lg:grid-cols-[1fr_1fr] lg:py-24">
        <div>
          <p className="eyebrow">A personal trading lab</p>
          <h1 className="display mt-5 text-balance text-[40px] sm:text-[52px] lg:text-[56px]">
            Learn how markets move <span className="text-accent">by living through them.</span>
          </h1>
          <p className="mt-6 max-w-lg text-[17px] leading-relaxed text-muted">
            Replay real market history one candle at a time, with nothing from the future on screen. Read
            evidence-cited research on any company. Strategy tests and trade reviews are next.
          </p>
          <div className="mt-9 flex flex-wrap gap-3">
            <Link
              href="/markets"
              className="rounded-md border border-fg bg-fg px-5 py-2.5 text-[14px] text-bg transition-colors hover:border-accent hover:bg-accent"
            >
              Start a replay
            </Link>
            <Link href="/research" className="rounded-md border border-line px-5 py-2.5 text-[14px] text-fg transition-colors hover:bg-panel">
              Read a research report
            </Link>
          </div>
        </div>
        <ReplayVisual />
      </section>

      <section className="border-y border-line bg-panel/60">
        <div className="mx-auto max-w-[1400px] px-4 py-20 sm:px-8 lg:py-28">
          <p className="eyebrow">Learning path</p>
          <h2 className="display mt-3 max-w-xl text-[32px] sm:text-[40px]">Practise first. Let the tools explain afterwards.</h2>
          <ol className="mt-12 divide-y divide-line border-y border-line">
            {PATH.map((step, i) => {
              const row = (
                <>
                  <span className="font-mono text-[12px] text-faint">{String(i + 1).padStart(2, "0")}</span>
                  <span>
                    <span className={`display block text-[22px] ${"href" in step ? "group-hover:text-accent" : "text-muted"}`}>{step.title}</span>
                    <span className="mt-1 block max-w-xl text-[14px] text-muted">{step.text}</span>
                  </span>
                  <span className={`font-mono text-[11px] uppercase tracking-[0.08em] ${step.status === "Available" ? "text-accent" : "text-faint"}`}>
                    {step.status}
                  </span>
                </>
              );
              const cls = "group grid grid-cols-[2.5rem_1fr_auto] items-baseline gap-x-4 py-6";
              return (
                <li key={step.title}>
                  {"href" in step ? (
                    <Link href={step.href} className={cls}>
                      {row}
                    </Link>
                  ) : (
                    <div className={cls}>{row}</div>
                  )}
                </li>
              );
            })}
          </ol>
        </div>
      </section>

      <footer className="mx-auto max-w-[1400px] px-4 py-10 text-[13px] text-faint sm:px-8">
        Market data comes from Yahoo Finance: free, delayed and for learning, not live trading. Research tooling only; not
        financial advice.
      </footer>
    </main>
  );
}
