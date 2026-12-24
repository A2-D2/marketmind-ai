// Same-origin proxy to the local Python API (charts, replay, LLM usage).
// Only an allowlist of paths is forwarded, to a fixed host, so the browser cannot make
// this server request arbitrary URLs. No env values or upstream headers are returned.
import { rejectUntrusted, LOCAL_HOST_RE } from "@/lib/server";
import type { NextRequest } from "next/server";

const API_URL = process.env.MARKETMIND_API_URL ?? "http://127.0.0.1:8765";

// method -> allowed upstream paths
const ALLOWED: Record<string, RegExp> = {
  GET: /^(study\/(course|documents|ideas)|health|bars|llm\/usage)$/,
  POST: /^(study\/(progress|documents|ideas|tutor|ideas\/[1-9][0-9]{0,17}\/refresh)|replay|replay\/[0-9a-f]{16}\/step)$/,
};

async function forward(request: NextRequest, ctx: RouteContext<"/api/py/[...path]">) {
  const { path } = await ctx.params;
  const joined = path.join("/");
  if (!ALLOWED[request.method]?.test(joined)) {
    return Response.json({ detail: "Not found." }, { status: 404 });
  }
  if (joined.startsWith("study/")) {
    if (!LOCAL_HOST_RE.test(request.headers.get("host") ?? "")) {
      return Response.json({ detail: "Forbidden." }, { status: 403 });
    }
    if (request.method === "POST") {
      const rejection = rejectUntrusted(request);
      if (rejection) return rejection;
    }
  }
  try {
    const upstream = await fetch(`${API_URL}/${joined}${request.nextUrl.search}`, {
      method: request.method,
      headers: { "Content-Type": "application/json" },
      body: request.method === "POST" ? await request.text() : undefined,
      cache: "no-store",
      signal: AbortSignal.timeout(60_000),
    });
    return new Response(upstream.body, {
      status: upstream.status,
      headers: { "Content-Type": "application/json", "Cache-Control": "no-store" },
    });
  } catch {
    return Response.json(
      {
        detail:
          "Market data service is not running. Start it from the repo root: " +
          ".venv/bin/uvicorn marketmind.api.app:app --app-dir src --host 127.0.0.1 --port 8765",
      },
      { status: 503 },
    );
  }
}

export const GET = forward;
export const POST = forward;
