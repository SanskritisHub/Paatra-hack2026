import test from "node:test";
import assert from "node:assert/strict";
import { createPitch } from "../packages/api/src/index.ts";

test("sends the idea to the configured server", async (t) => {
  t.mock.method(globalThis, "fetch", async (url, options) => {
    assert.equal(url, "https://example.org/api/pitch");
    assert.deepEqual(JSON.parse(options.body), { idea: "demo" });
    return Response.json({ pitch: "ok" });
  });
  assert.equal((await createPitch("https://example.org/", "demo")).pitch, "ok");
});

test("rejects malformed responses", async (t) => {
  t.mock.method(globalThis, "fetch", async () => Response.json({ pitch: 42 }));
  await assert.rejects(
    createPitch("https://example.org", "demo"),
    /Invalid pitch/,
  );
});
