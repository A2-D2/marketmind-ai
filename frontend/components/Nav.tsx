"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { useEffect, useState } from "react";

const LINKS = [
  { href: "/learn", label: "Learn" },
  { href: "/research", label: "Research" },
  { href: "/library", label: "Library" },
  { href: "/updates", label: "Updates" },
  { href: "/markets", label: "Charts" },
];

interface Usage {
  month: string;
  spent_usd: number;
  budget_usd: number | null;
  status: "ok" | "warning" | "exceeded" | "no_budget";
}

// Monthly LLM spend (estimate) vs budget. Hidden if the local Python API is not running.
function Spend() {
  const [u, setU] = useState<Usage | null>(null);
  const path = usePathname();
  useEffect(() => {
    let live = true;
    fetch("/api/py/llm/usage")
      .then((r) => (r.ok ? r.json() : null))
      .then((j) => live && setU(j))
      .catch(() => live && setU(null));
    return () => {
      live = false;
    };
  }, [path]);
  if (!u) return null;
  const tone = u.status === "exceeded" ? "text-down" : u.status === "warning" ? "text-warn" : "text-faint";
  return (
    <span
      className={`hidden font-mono text-[11px] sm:block ${tone}`}
      title={`Estimated LLM spend in ${u.month} against your soft budget. A local estimate, not a limit enforced by the provider.`}
    >
      LLM est. ${u.spent_usd.toFixed(2)}
      {u.budget_usd !== null && ` of $${u.budget_usd.toFixed(0)}`}
    </span>
  );
}

export default function Nav() {
  const path = usePathname();
  return (
    <header className="sticky top-0 z-20 border-b border-line bg-bg/90 backdrop-blur">
      <div className="mx-auto flex flex-wrap min-h-14 max-w-[1600px] items-center gap-x-8 gap-y-1 py-2 px-4 sm:px-8">
        <Link href="/" className="display text-[20px] text-fg">
          MarketMind
        </Link>
        <nav className="order-last flex w-full justify-between sm:order-none sm:w-auto sm:gap-5">
          {LINKS.map((l) => {
            const active = path.startsWith(l.href);
            return (
              <Link
                key={l.href}
                href={l.href}
                aria-current={active ? "page" : undefined}
                className={`border-b py-1 text-[14px] transition-colors ${
                  active ? "border-fg text-fg" : "border-transparent text-muted hover:text-fg"
                }`}
              >
                {l.label}
              </Link>
            );
          })}
        </nav>
        <div className="ml-auto">
          <Spend />
        </div>
      </div>
    </header>
  );
}
