import { randomBytes, scrypt, timingSafeEqual } from "node:crypto";
import { promisify } from "node:util";
import jwt from "jsonwebtoken";
import { env } from "../env";
import { ApiError } from "../api/errors/ApiError";
const derive = promisify(scrypt);
export async function hash(
  password: string,
  salt = randomBytes(16).toString("hex"),
) {
  const key = (await derive(password, salt, 64)) as Buffer;
  return salt + ":" + key.toString("hex");
}
export async function matches(password: string, encoded: string) {
  return timingSafeEqual(
    Buffer.from(encoded),
    Buffer.from(await hash(password, encoded.split(":")[0])),
  );
}
export function token(id: string) {
  return {
    access_token: jwt.sign({}, env.JWT_SECRET, {
      subject: id,
      expiresIn: "1h",
      algorithm: "HS256",
    }),
  };
}
export function subject(header?: string) {
  if (header?.startsWith("Bearer ")) {
    try {
      const payload = jwt.verify(header.slice(7), env.JWT_SECRET, {
        algorithms: ["HS256"],
      });
      if (typeof payload !== "string" && typeof payload.sub === "string")
        return payload.sub;
    } catch {
      throw new ApiError(401, "Invalid or expired token");
    }
  }
  throw new ApiError(401, "Bearer token required");
}
