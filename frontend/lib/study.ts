import { useEffect, useState } from "react";

export async function request<T>(path: string, body?: unknown): Promise<T> {
  const response = await fetch(
    "/api/py/study/" + path,
    body === undefined
      ? { cache: "no-store" }
      : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) },
  );
  const value = await response.json();
  if (!response.ok)
    throw new Error(
      typeof value.detail === "string"
        ? value.detail
        : value.detail?.[0]?.msg || value.error || "Check your input and try again.",
    );
  return value;
}

export function useList<T>(endpoint: string) {
  const [items, setItems] = useState<T[]>([]);
  const [more, setMore] = useState(false);
  const [busy, setBusy] = useState(true);
  const [message, setMessage] = useState("");
  useEffect(() => {
    let live = true;
    request<{ items: T[]; more: boolean }>(endpoint)
      .then((page) => {
        if (live) {
          setItems(page.items);
          setMore(page.more);
        }
      })
      .catch((e) => {
        if (live) setMessage(e.message);
      })
      .finally(() => {
        if (live) setBusy(false);
      });
    return () => {
      live = false;
    };
  }, [endpoint]);
  async function load(query = "", append = false) {
    const page = await request<{ items: T[]; more: boolean }>(endpoint + query);
    setItems((old) => (append ? [...old, ...page.items] : page.items));
    setMore(page.more);
  }
  async function perform(action: () => Promise<void>) {
    setBusy(true);
    setMessage("");
    try {
      await action();
    } catch (e) {
      setMessage(e instanceof Error ? e.message : "Request failed.");
    } finally {
      setBusy(false);
    }
  }
  return { items, setItems, busy, message, setMessage, more, perform, load };
}
