import { z } from "zod";
import {
  credentials,
  project,
  pitch,
} from "../api/controllers/requests/schemas";
function operation(
  summary: string,
  status = 200,
  body?: z.ZodType,
  secure = false,
) {
  return {
    summary,
    security: secure ? [{ bearerAuth: [] }] : [],
    requestBody: body
      ? {
          required: true,
          content: {
            "application/json": {
              schema: z.toJSONSchema(body, { io: "input" }),
            },
          },
        }
      : undefined,
    responses: {
      [status]: { description: "Success" },
      default: { description: "Request failed" },
    },
  };
}
export const spec = {
  openapi: "3.1.0",
  info: { title: "Hackathon API", version: "1.0.0" },
  components: {
    securitySchemes: {
      bearerAuth: { type: "http", scheme: "bearer", bearerFormat: "JWT" },
    },
  },
  paths: {
    "/api/health": { get: operation("Database health") },
    "/api/pitch": { post: operation("Generate a sample pitch", 200, pitch) },
    "/api/v1/auth/register": {
      post: operation("Create an account and get a token", 201, credentials),
    },
    "/api/v1/auth/login": { post: operation("Get a token", 200, credentials) },
    "/api/v1/projects": {
      get: operation("List my first 100 projects", 200, undefined, true),
      post: operation("Create project", 201, project, true),
    },
    "/api/v1/projects/{id}": {
      parameters: [
        { name: "id", in: "path", required: true, schema: { type: "string" } },
      ],
      get: operation("Read project", 200, undefined, true),
      put: operation("Replace project", 200, project, true),
      delete: operation("Delete project", 204, undefined, true),
    },
  },
};
