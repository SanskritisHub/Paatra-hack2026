import { Router } from "express";
import { AuthService } from "../services/AuthService";
import { credentials } from "./requests/schemas";
export function authController(service: AuthService) {
  const router = Router();
  router.post("/register", async (req, res) => {
    res.status(201).json(await service.register(credentials.parse(req.body)));
  });
  router.post("/login", async (req, res) => {
    res.json(await service.login(credentials.parse(req.body)));
  });
  return router;
}
