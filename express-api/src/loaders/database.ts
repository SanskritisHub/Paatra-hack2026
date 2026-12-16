import "reflect-metadata";
import { DataSource } from "typeorm";
import { env } from "../env";
import { Users } from "../api/models/User";
import { Projects } from "../api/models/Project";
import { Initial1700000000000 } from "../database/migrations/Initial1700000000000";

export function database(memory = false) {
  const shared = {
    entities: [Users, Projects],
    migrations: [Initial1700000000000],
    synchronize: false,
  };
  if (!memory && env.DATABASE_URL)
    return new DataSource({
      ...shared,
      type: "postgres",
      url: env.DATABASE_URL,
    });
  return new DataSource({
    ...shared,
    type: "sqljs",
    ...(memory ? {} : { location: env.SQLITE_PATH, autoSave: true }),
  });
}
