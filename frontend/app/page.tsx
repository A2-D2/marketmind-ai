import Link from "next/link";
const PATH = [
  {
    title: "Study a business",
    text: "Work through six lessons on ownership, cash flow, valuation and risk. Save your reasoning and question it with the tutor.",
    href: "/learn",
  },
  {
    title: "Research a company",
    text: "Read a saved report or run a new investigation with sources from filings, financials and news.",
    href: "/research",
  },
  {
    title: "Build your library",
    text: "Import your notes and documents, then search for the passage behind an idea.",
    href: "/library",
  },
  {
    title: "Check a trader’s opinion",
    text: "Record the original call privately and compare its levels with delayed daily prices.",
    href: "/updates",
  },
  { title: "Replay a chart", text: "Test an observation one candle at a time.", href: "/markets" },
];

export default function Home() {
  return (
    <main className="mx-auto max-w-5xl px-5 py-14 sm:px-10 sm:py-24">
      <p className="eyebrow">Personal equity research</p>
      <h1 className="display mt-5 text-5xl sm:text-7xl">
        Study the business.
        <br />
        <span className="text-accent">Make your own case.</span>
      </h1>
      <p className="mt-6 max-w-xl text-lg text-muted">
        Start with a company, write down what you believe and look for evidence that could change your mind.
      </p>
      <ol className="mt-12 divide-y divide-line border-y border-line">
        {PATH.map((item, i) => (
          <li key={item.href}>
            <Link href={item.href} className="group grid grid-cols-[2rem_1fr_auto] gap-3 py-6 items-baseline">
              <span className="eyebrow">0{i + 1}</span>
              <span>
                <span className="display block text-2xl group-hover:text-accent">{item.title}</span>
                <span className="mt-2 block text-muted">{item.text}</span>
              </span>
              <span aria-hidden>→</span>
            </Link>
          </li>
        ))}
      </ol>
      <footer className="mt-8 text-sm text-faint">
        For education only. Yahoo Finance market data is free and delayed.
      </footer>
    </main>
  );
}
