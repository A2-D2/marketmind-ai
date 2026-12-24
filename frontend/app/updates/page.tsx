"use client";
import { request, useList } from "@/lib/study";

type Outcome = {
  status: string;
  provider: string;
  entered: string | null;
  through: string | null;
  target: number;
  as_of: number;
};
type Idea = {
  id: number;
  source: string;
  published: string;
  original: string;
  details: null | {
    ticker: string;
    side: string;
    entry: number | null;
    stop: number | null;
    targets: number[];
    rationale: string | null;
  };
  outcome: Outcome | null;
};

export default function Updates() {
  const { items, setItems, busy, message, setMessage, more, perform, load } = useList<Idea>("ideas");
  return (
    <main className="study">
      <p className="eyebrow mb-3">Private notes · Unverified opinions</p>
      <h1>Trading updates</h1>
      <div className="mt-9 grid gap-12 md:grid-cols-[20rem_1fr]">
        <section>
          <h2>Record an opinion</h2>
          <form
            className="mt-5 space-y-4"
            onSubmit={(e) => {
              e.preventDefault();
              const form = e.currentTarget;
              void perform(async () => {
                const result = await request<{ added: number; duplicates: number; skipped: number[] }>(
                  "ideas",
                  Object.fromEntries(new FormData(form)),
                );
                setMessage(
                  result.added +
                    " added · " +
                    result.duplicates +
                    " duplicates" +
                    (result.skipped.length ? " · Check lines " + result.skipped.join(", ") : ""),
                );
                if (!result.skipped.length) form.reset();
                await load();
              });
            }}
          >
            <label>
              Private source or alias
              <input name="source" required maxLength={120} />
            </label>
            <label>
              Published on
              <input name="published" type="date" required />
            </label>
            <label>
              One idea per line
              <textarea
                required
                name="text"
                rows={7}
                maxLength={10000}
                placeholder="Long XYZ entry 50 stop 47 targets 55/60 because demand improved"
              />
            </label>
            <p className="text-sm text-muted">
              Use an uppercase ticker, single entry and stop prices, slash-separated targets and “because” for
              the rationale. Prefix a line with YYYY-MM-DD to override the date above. Check the extraction
              before tracking.
            </p>
            <button disabled={busy} className="primary">
              Extract locally
            </button>
          </form>
          <p role="status" className="mt-3">
            {message}
          </p>
        </section>
        <section>
          <h2>Check against subsequent prices</h2>
          <p className="mt-3 mb-6 text-muted">
            Refresh sends the ticker and date range to the market provider. Free, delayed daily candles after
            publication show touches of the entry, stop and nearest target. Same-day conflicts are ambiguous.
            These are observations, not fills.
          </p>
          {!items.length && !busy && <p>No ideas recorded yet.</p>}
          {items.map(({ id, source, published, original, details: d, outcome: o }) =>
            !d ? (
              <article key={id} className="border-t border-line space-y-3 py-6">
                <p className="eyebrow">
                  {published} · {source}
                </p>
                <p>{original}</p>
                <p className="text-muted">Ambiguous update. Add a corrected line to track.</p>
              </article>
            ) : (
              <article key={id} className="border-t border-line space-y-3 py-6">
                <p className="eyebrow">
                  {published} · {source}
                </p>
                <h2>
                  {d.ticker} · {d.side}
                </h2>
                <p>{d.rationale || "No rationale extracted"}</p>
                <p className="font-mono text-sm">
                  Entry {d.entry ?? "—"} · Stop {d.stop ?? "—"} · Targets {d.targets.join(" / ") || "—"}
                </p>
                <details className="text-muted">
                  <summary>Original opinion</summary>
                  {original}
                </details>
                {o && (
                  <p>
                    <strong>{o.status}</strong> {o.entered && "· Entry touched " + o.entered}{" "}
                    {o.through && "· Through " + o.through}
                    <br />
                    <span className="text-sm text-muted">
                      {o.provider} · delayed · retrieved {new Date(o.as_of * 1000).toLocaleString()}
                    </span>
                  </p>
                )}
                {d.entry && d.stop && d.targets.length > 0 ? (
                  <button
                    disabled={busy}
                    onClick={() =>
                      perform(async () => {
                        const outcome = await request<Outcome>("ideas/" + id + "/refresh", {});
                        setItems((old) => old.map((item) => (item.id === id ? { ...item, outcome } : item)));
                      })
                    }
                  >
                    Refresh outcome
                  </button>
                ) : (
                  <p className="text-muted">Missing levels. Add a corrected line to track.</p>
                )}
              </article>
            ),
          )}
          {more && (
            <button
              disabled={busy}
              onClick={() => perform(() => load("?before=" + items[items.length - 1].id, true))}
            >
              Show older updates
            </button>
          )}
        </section>
      </div>
    </main>
  );
}
