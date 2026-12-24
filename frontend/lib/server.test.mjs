// node --test: the boundary of the paid research endpoint.
import assert from "node:assert/strict";
import { test } from "node:test";
import { rejectUntrusted } from "./server.ts";

const req = (headers) => new Request("http://x/api/research", { method: "POST", headers });
const ok = { host: "localhost:3000", origin: "http://localhost:3000", "content-type": "application/json" };

test("same-origin JSON from localhost passes", () => {
  assert.equal(rejectUntrusted(req(ok)), null);
  assert.equal(rejectUntrusted(req({ ...ok, host: "127.0.0.1:3000", origin: "http://127.0.0.1:3000" })), null);
});

test("foreign host, origin or content type is refused", () => {
  assert.equal(rejectUntrusted(req({ ...ok, host: "evil.example", origin: "http://evil.example" })).status, 403);
  assert.equal(rejectUntrusted(req({ ...ok, origin: "https://evil.example" })).status, 403);
  assert.equal(rejectUntrusted(req({ ...ok, origin: "http://localhost:4000" })).status, 403);
  assert.equal(rejectUntrusted(req({ host: ok.host, "content-type": ok["content-type"] })).status, 403);
  assert.equal(rejectUntrusted(req({ ...ok, "content-type": "text/plain" })).status, 415);
});
