"use client";
import { useState } from "react";
import { request, useList } from "@/lib/study";

type Item = {
  id: number;
  title: string;
  source: string;
  filename: string | null;
  parts?: number;
  imported?: string;
  part?: number;
  body?: string;
};

async function readFile(file: File) {
  if (!/\.(pdf|md|txt)$/i.test(file.name) || file.size > 2_000_000)
    throw new Error("Choose a PDF, Markdown or plain text file up to 2 MB.");
  const bytes = await file.arrayBuffer();
  if (!/\.pdf$/i.test(file.name)) return { text: new TextDecoder("utf-8", { fatal: true }).decode(bytes) };
  let binary = "";
  for (const byte of new Uint8Array(bytes)) binary += String.fromCharCode(byte);
  return { pdf: btoa(binary) };
}

export default function Library() {
  const { items, busy, message, setMessage, more, perform, load } = useList<Item>("documents");
  const [query, setQuery] = useState("");
  const [filter, setFilter] = useState("");
  return (
    <main className="study">
      <p className="eyebrow mb-3">Personal archive</p>
      <h1>Knowledge library</h1>
      <p className="mt-4 text-muted">
        Search locally. Only excerpts you opt into sharing in Learn go to the tutor.
      </p>
      <div className="mt-9 grid gap-12 md:grid-cols-[19rem_1fr]">
        <section>
          <h2>Add a source</h2>
          <form
            className="mt-5 space-y-4"
            onSubmit={(e) => {
              e.preventDefault();
              const form = e.currentTarget;
              void perform(async () => {
                const data = new FormData(form);
                const file = data.get("file") as File;
                const text = String(data.get("text")).trim();
                if (!!file.name === !!text) throw new Error("Paste text or choose one document.");
                const result = await request<{ duplicate: boolean; title: string; parts: number }>(
                  "documents",
                  {
                    title: data.get("title"),
                    source: data.get("source"),
                    filename: file.name || null,
                    ...(file.name ? await readFile(file) : { text }),
                  },
                );
                setMessage(
                  (result.duplicate ? "Already indexed · " : "Added · ") +
                    result.title +
                    " · " +
                    result.parts +
                    " passages",
                );
                form.reset();
                setQuery("");
                setFilter("");
                await load();
              });
            }}
          >
            <label>
              Title
              <input required name="title" maxLength={150} />
            </label>
            <label>
              Author or source
              <input required name="source" maxLength={200} />
            </label>
            <label>
              Paste a note
              <textarea name="text" rows={6} maxLength={500000} />
            </label>
            <label>
              Or upload PDF, TXT or MD · 2 MB
              <input name="file" type="file" accept=".txt,.md,.pdf" />
            </label>
            <button className="primary" disabled={busy}>
              Add to library
            </button>
          </form>
          <p className="mt-3" role="status">
            {message}
          </p>
        </section>
        <section>
          <form
            className="flex items-end gap-4"
            onSubmit={(e) => {
              e.preventDefault();
              void perform(async () => {
                await load("?q=" + encodeURIComponent(query));
                setFilter(query);
              });
            }}
          >
            <label className="grow">
              Search titles and passages
              <input
                type="search"
                maxLength={300}
                value={query}
                onChange={(e) => setQuery(e.target.value)}
                placeholder="Try operating cash flow"
              />
            </label>
            <button disabled={busy} className="pb-3">
              Search
            </button>
          </form>
          <p className="eyebrow my-6">
            {filter.trim() ? "Matches for “" + filter + "”" : "Recent documents"}
          </p>
          {items.map((item) => (
            <article className="border-t border-line py-5" key={item.id + "-" + item.part}>
              <h2>{item.title}</h2>
              <p className="text-sm text-muted mt-2">
                #{item.id} · {item.source} {item.filename && "· " + item.filename} ·{" "}
                {item.part ? "Part " + item.part : item.parts + " passages · " + item.imported + " UTC"}
              </p>
              {item.body && <p className="mt-3">{item.body}</p>}
            </article>
          ))}
          {!busy && !items.length && (
            <p>{filter ? "No passages match." : "Add your first note to start searching."}</p>
          )}
          {more && (
            <button
              disabled={busy}
              onClick={() =>
                perform(() => load("?q=" + encodeURIComponent(filter) + "&offset=" + items.length, true))
              }
            >
              Show more
            </button>
          )}
        </section>
      </div>
    </main>
  );
}
