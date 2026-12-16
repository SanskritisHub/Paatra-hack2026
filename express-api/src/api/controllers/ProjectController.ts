import { Router } from "express";
import { ProjectService } from "../services/ProjectService";
import { present } from "./responses/ProjectResponse";
import { project } from "./requests/schemas";
import { subject } from "../../auth/security";
export function projectController(service: ProjectService) {
  const router = Router();
  router.use((req, res, next) => {
    res.locals.owner = subject(req.headers.authorization);
    next();
  });
  router.get("/", async (_, res) => {
    res.json((await service.list(res.locals.owner)).map(present));
  });
  router.post("/", async (req, res) => {
    res
      .status(201)
      .json(
        present(
          await service.create(res.locals.owner, project.parse(req.body)),
        ),
      );
  });
  router.get("/:id", async (req, res) => {
    res.json(present(await service.get(res.locals.owner, req.params.id)));
  });
  router.put("/:id", async (req, res) => {
    res.json(
      present(
        await service.update(
          res.locals.owner,
          req.params.id,
          project.parse(req.body),
        ),
      ),
    );
  });
  router.delete("/:id", async (req, res) => {
    await service.delete(res.locals.owner, req.params.id);
    res.sendStatus(204);
  });
  return router;
}
