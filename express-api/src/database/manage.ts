import { database } from "../loaders/database";
import { seed } from "./seeds/demo";
import { env } from "../env";
async function main() {
  const db = await database().initialize();
  try {
    switch (process.argv[2]) {
      case "up":
        await db.runMigrations();
        break;
      case "down":
        await db.undoLastMigration();
        break;
      case "seed":
        if (env.NODE_ENV === "production") throw Error("Development only");
        await seed(db);
        break;
      default:
        throw Error("Expected up, down or seed");
    }
  } finally {
    await db.destroy();
  }
}
void main();
