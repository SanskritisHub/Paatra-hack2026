import express from "express";
import cors from "cors";
import helmet from "helmet";
import { randomUUID } from "node:crypto";
import { rateLimit } from "express-rate-limit";
import swagger from "swagger-ui-express";
import { DataSource } from "typeorm";
import { spec } from "./swagger";
import { env } from "../env";
import { log } from "../lib/logger";
import { errors } from "../api/middlewares/errors";
import { authController } from "../api/controllers/AuthController";
import { projectController } from "../api/controllers/ProjectController";
import { pitch } from "../api/controllers/requests/schemas";
import { AuthService } from "../api/services/AuthService";
import { ProjectService } from "../api/services/ProjectService";
import { createPitch } from "../api/services/PitchService";
import { UserRepository } from "../api/repositories/UserRepository";
import { ProjectRepository } from "../api/repositories/ProjectRepository";

export function buildApp(db: DataSource) {
  const app = express();
  app.use(helmet(), cors({ origin: env.WEB_ORIGIN }));
  app.use((req, res, next) => {
    const requestId = randomUUID();
    res.locals.requestId = requestId;
    res.set("X-Request-Id", requestId);
    res.on("finish", () =>
      log.info({
        requestId,
        method: req.method,
        route: req.route?.path,
        status: res.statusCode,
      }),
    );
    next();
  });
  app.use(express.json({ limit: "16kb" }));
  app.get("/api/health", async (_, res) => {
    await db.query("SELECT 1");
    res.json({ ok: true });
  });
  app.post("/api/pitch", (req, res) => {
    res.json(createPitch(pitch.parse(req.body).idea));
  });
  app.use(
    "/api/v1/auth",
    rateLimit({
      windowMs: 60000,
      limit: 20,
      message: { error: "Too many attempts" },
    }),
    authController(new AuthService(new UserRepository(db))),
  );
  app.use(
    "/api/v1/projects",
    projectController(new ProjectService(new ProjectRepository(db))),
  );
  app.get("/openapi.json", (_, res) => {
    res.json(spec);
  });
  app.use("/docs", swagger.serve, swagger.setup(spec));
  app.use((_, res) => {
    res.status(404).json({ error: "Not found" });
  });
  app.use(errors);
  return app;
}
