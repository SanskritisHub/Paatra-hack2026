import assert from "node:assert/strict";
const base = "http://127.0.0.1:8000/api/";
assert.equal((await (await fetch(base + "health")).json()).ok, true);
const send = (idea) =>
  fetch(base + "pitch", {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Origin: "http://localhost:5173",
    },
    body: JSON.stringify({ idea }),
  });
const response = await send("A mentor matching app");
assert.equal(
  response.headers.get("access-control-allow-origin"),
  "http://localhost:5173",
);
assert.ok((await response.json()).pitch?.length);
for (const input of [" ", "x".repeat(301), 42]) {
  assert.ok([400, 422].includes((await send(input)).status));
}
console.log("Health, pitch, CORS header and validation passed");
