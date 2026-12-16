const test = require("node:test");
const assert = require("node:assert/strict");
const { ProjectService } = require("../../dist/api/services/ProjectService");
test("project lookup scopes by owner and hides missing records", async () => {
  const service = new ProjectService({
    find: async (owner, id) => {
      assert.equal(owner, "alice");
      assert.equal(id, "p1");
      return null;
    },
  });
  await assert.rejects(service.get("alice", "p1"), { status: 404 });
});
