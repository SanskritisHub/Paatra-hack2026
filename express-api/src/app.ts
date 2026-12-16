import { database } from "./loaders/database";
import { buildApp } from "./loaders/express";
import { env } from "./env";
import { log } from "./lib/logger";
async function start() {
  const db = await database().initialize();
  if (env.NODE_ENV !== "production") await db.runMigrations();
  else if (await db.showMigrations()) throw Error("Pending migrations");
  const server = buildApp(db).listen(env.PORT, () =>
    log.info({ port: env.PORT }, "API listening"),
  );
  for (const signal of ["SIGINT", "SIGTERM"])
    process.once(signal, () => server.close(() => void db.destroy()));
}
start().catch((e) => {
  log.error(
    { type: e.name },
    "Startup failed. Check database connectivity and migrations.",
  );
  process.exit(1);
});
