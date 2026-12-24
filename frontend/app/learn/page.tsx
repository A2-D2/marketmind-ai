"use client";
import { useState, useEffect } from "react";
import { request } from "@/lib/study";

type Lesson = {
  key: string;
  title: string;
  unit: string;
  text: string;
  exercise: string;
  check: string;
  reference: string;
  url: string;
  answer: string;
  complete: boolean;
};
type Reply = {
  challenge: string;
  knowledge_gap: string;
  evidence: { source: string; text: string; unverified?: boolean }[];
  cached: boolean;
};

function Tutor({ lesson }: { lesson: string }) {
  const [reply, setReply] = useState<Reply>();
  const [error, setError] = useState("");
  const [pending, setPending] = useState(false);
  return (
    <section className="mt-10 border-t border-line pt-7">
      <h2>Ask the tutor</h2>
      <form
        className="mt-4 space-y-4"
        onSubmit={async (e) => {
          e.preventDefault();
          const form = e.currentTarget;
          const data = new FormData(form);
          const include_library = data.has("share");
          (form.elements.namedItem("share") as HTMLInputElement).checked = false;
          setPending(true);
          setReply(undefined);
          setError("");
          try {
            setReply(
              await request<Reply>("tutor", {
                lesson,
                question: data.get("question"),
                ticker: data.get("ticker"),
                include_library,
              }),
            );
          } catch (err) {
            setError(String(err));
          } finally {
            setPending(false);
          }
        }}
      >
        <label>
          Question about this lesson
          <textarea
            name="question"
            required
            minLength={3}
            maxLength={600}
            placeholder="What could weaken my argument?"
          />
        </label>
        <label>
          Company ticker, optional
          <input name="ticker" maxLength={12} placeholder="Include free, delayed Yahoo financials" />
        </label>
        <label>
          <input type="checkbox" name="share" disabled={pending} /> Send up to three matching library excerpts
          for this question only
        </label>
        <p className="text-sm text-muted">
          OpenAI receives the question, lesson context and any selected evidence. Your exercise stays local.
          New answers use the estimated monthly budget.
        </p>
        <button className="primary" disabled={pending}>
          {pending ? "Reading…" : "Ask tutor"}
        </button>
      </form>
      {error && <p role="alert">{error}</p>}
      {reply && (
        <div aria-live="polite" className="mt-6 space-y-4">
          <p className="eyebrow">Selected evidence {reply.cached && "· cached"}</p>
          {reply.evidence.map((ev, i) =>
            ev.unverified ? (
              <details key={i}>
                <summary>{ev.source} · View imported text</summary>
                <blockquote className="border-l-2 border-line pl-4">{ev.text}</blockquote>
              </details>
            ) : (
              <blockquote className="border-l-2 border-line pl-4" key={i}>
                {ev.text}
                <footer className="text-sm text-muted">{ev.source}</footer>
              </blockquote>
            ),
          )}
          <p>
            <strong>Challenge your assumption</strong>
            <br />
            {reply.challenge}
          </p>
          <p>
            <strong>Check your understanding</strong>
            <br />
            {reply.knowledge_gap}
          </p>
        </div>
      )}
    </section>
  );
}

export default function Learn() {
  const [course, setCourse] = useState<Lesson[]>([]);
  const [index, setIndex] = useState(0);
  const [message, setMessage] = useState("");
  const [drafts, setDrafts] = useState<Record<string, Lesson>>({});
  const [saving, setSaving] = useState(false);
  useEffect(() => {
    request<Lesson[]>("course")
      .then((data) => {
        setCourse(data);
        setIndex(
          Math.max(
            0,
            data.findIndex((l) => !l.complete),
          ),
        );
      })
      .catch((e) => setMessage(e.message));
  }, []);
  const lesson = drafts[course[index]?.key] ?? course[index];
  if (!lesson) return <main className="study">{message || "Loading lessons…"}</main>;
  function edit(change: Partial<Lesson>) {
    setDrafts({ ...drafts, [lesson.key]: { ...lesson, ...change } });
    setMessage("Unsaved changes");
  }
  return (
    <main className="study grid gap-10 md:grid-cols-[16rem_1fr] md:gap-16">
      <aside>
        <p className="eyebrow mb-5">
          Curriculum · {course.filter((l) => l.complete).length} of {course.length} complete
        </p>
        {course.map((l, i) => (
          <button
            key={l.key}
            disabled={saving}
            aria-current={i === index ? "step" : undefined}
            onClick={() => {
              setIndex(i);
              setMessage(drafts[l.key] ? "Unsaved changes" : "");
            }}
            className={`flex w-full gap-3 border-t border-line py-3 text-left ${index === i ? "font-semibold" : "font-normal"}`}
          >
            <span>{drafts[l.key] ? "*" : l.complete ? "✓" : "0" + (i + 1)}</span>
            {l.title}
          </button>
        ))}
      </aside>
      <article key={lesson.key} className="max-w-2xl">
        <p className="eyebrow mb-4">
          {lesson.unit} · Lesson {index + 1}
        </p>
        <h1>{lesson.title}</h1>
        <p className="my-5 font-serif text-xl leading-relaxed">{lesson.text}</p>
        <a href={lesson.url} target="_blank" rel="noreferrer">
          Further reading · {lesson.reference} ↗
        </a>
        <section className="mt-9 border-t border-line pt-7 space-y-4">
          <h2>Try it yourself</h2>
          <p>{lesson.exercise}</p>
          <textarea
            aria-label="Your exercise response"
            rows={5}
            maxLength={5000}
            disabled={saving}
            value={lesson.answer}
            onChange={(e) => edit({ answer: e.target.value })}
          />
          <details>
            <summary>Compare your reasoning</summary>
            <p className="mt-2 text-muted">{lesson.check}</p>
          </details>
          <label>
            <input
              type="checkbox"
              checked={lesson.complete}
              disabled={saving}
              onChange={(e) => edit({ complete: e.target.checked })}
            />{" "}
            Mark complete
          </label>
          <button
            className="primary"
            disabled={saving}
            onClick={async () => {
              setSaving(true);
              try {
                await request("progress", {
                  lesson: lesson.key,
                  answer: lesson.answer,
                  complete: lesson.complete,
                });
                setCourse(course.map((l) => (l.key === lesson.key ? lesson : l)));
                const remaining = { ...drafts };
                delete remaining[lesson.key];
                setDrafts(remaining);
                setMessage("Saved locally");
              } catch (e) {
                setMessage(String(e));
              } finally {
                setSaving(false);
              }
            }}
          >
            Save progress
          </button>
          <span role="status" className="ml-3 text-muted">
            {message}
          </span>
        </section>
        <Tutor lesson={lesson.key} />
      </article>
    </main>
  );
}
