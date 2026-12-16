process.env.NODE_ENV = "test";
const test = require("node:test");
const assert = require("node:assert/strict");
const request = require("supertest");
const { database } = require("../../dist/loaders/database");
const { buildApp } = require("../../dist/loaders/express");
test("migrations, accounts and project isolation", async (t) => {
  const db = await database(true).initialize();
  t.after(() => db.destroy());
  await db.runMigrations();
  const api = request(buildApp(db));
  const url = "/api/v1/projects";
  const creds = (username) => ({ username, password: "example_password_123" });
  const signup = async (name) =>
    "Bearer " +
    (await api.post("/api/v1/auth/register").send(creds(name)).expect(201)).body
      .access_token;
  const alice = await signup("alice"),
    bob = await signup("bob");
  await api.post("/api/v1/auth/register").send(creds("alice")).expect(409);
  await api.post("/api/v1/auth/login").send(creds("alice")).expect(200);
  await api.get(url).expect(401);
  await api.get("/docs/").expect(200);
  await api.get("/openapi.json").expect(200);
  await api
    .post(url)
    .set("Authorization", alice)
    .send({ title: " " })
    .expect(400);
  const row = (
    await api
      .post(url)
      .set("Authorization", alice)
      .send({ title: "Demo" })
      .expect(201)
  ).body;
  const path = url + "/" + row.id;
  await api.get(url).set("Authorization", bob).expect(200, []);
  await api.get(path).set("Authorization", bob).expect(404);
  await api
    .put(path)
    .set("Authorization", bob)
    .send({ title: "Other" })
    .expect(404);
  await api.delete(path).set("Authorization", bob).expect(404);
  const updated = await api
    .put(path)
    .set("Authorization", alice)
    .send({ title: "Updated" })
    .expect(200);
  assert.equal(updated.body.title, "Updated");
  await api.delete(path).set("Authorization", alice).expect(204);
  await api.get(path).set("Authorization", alice).expect(404);
  await db.undoLastMigration();
  assert.equal(await db.showMigrations(), true);
});
