import { ErrorRequestHandler } from "express";
import { ApiError } from "../errors/ApiError";
import { ZodError } from "zod";
import { log } from "../../lib/logger";
export const errors: ErrorRequestHandler = (err, req, res, next) => {
  if (res.headersSent) return next(err);
  if (err instanceof ZodError) {
    res
      .status(400)
      .json({
        error: "Validation failed",
        issues: err.issues.map((i) => ({
          field: i.path.join("."),
          message: i.message,
        })),
      });
    return;
  }
  if (err instanceof ApiError) {
    res.status(err.status).json({ error: err.message });
    return;
  }
  if ([400, 413, 415].includes(err.status)) {
    res.status(err.status).json({ error: "Invalid request body" });
    return;
  }
  log.error(
    { requestId: res.locals.requestId, type: err.name },
    "Unhandled error",
  );
  res.status(500).json({ error: "Internal error" });
};
