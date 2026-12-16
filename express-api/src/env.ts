import "dotenv/config";
import { randomBytes } from "node:crypto";
import { z } from "zod";

const config = z
  .object({
    NODE_ENV: z
      .enum(["development", "test", "production"])
      .default("development"),
    PORT: z.coerce.number().int().min(1).max(65535).default(8000),
    WEB_ORIGIN: z.url().default("http://localhost:5173"),
    DATABASE_URL: z
      .string()
      .regex(/^postgres(ql)?:\/\//)
      .optional(),
    SQLITE_PATH: z.string().default("starter.sqlite"),
    JWT_SECRET: z.string().min(32).optional(),
  })
  .parse(process.env);
if (
  config.NODE_ENV === "production" &&
  (!config.JWT_SECRET || !config.DATABASE_URL)
)
  throw Error("Production requires JWT_SECRET and DATABASE_URL");
export const env = {
  ...config,
  JWT_SECRET: config.JWT_SECRET ?? randomBytes(48).toString("hex"),
};
