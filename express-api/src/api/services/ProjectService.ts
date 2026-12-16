import { randomUUID } from "node:crypto";
import { ProjectRepository } from "../repositories/ProjectRepository";
import { ProjectInput } from "../controllers/requests/schemas";
import { ApiError } from "../errors/ApiError";
export class ProjectService {
  constructor(private projects: ProjectRepository) {}
  list(owner: string) {
    return this.projects.list(owner);
  }
  async get(owner: string, id: string) {
    const row = await this.projects.find(owner, id);
    if (!row) throw new ApiError(404, "Project not found");
    return row;
  }
  async create(ownerId: string, input: ProjectInput) {
    const row = { ...input, id: randomUUID(), ownerId };
    await this.projects.add(row);
    return row;
  }
  async update(owner: string, id: string, input: ProjectInput) {
    await this.projects.replace(owner, id, input);
    return this.get(owner, id);
  }
  async delete(owner: string, id: string) {
    if (!(await this.projects.remove(owner, id)))
      throw new ApiError(404, "Project not found");
  }
}
