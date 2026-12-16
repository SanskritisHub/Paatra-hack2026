import { DataSource } from "typeorm";
import { Projects, Project } from "../models/Project";
export class ProjectRepository {
  constructor(private db: DataSource) {}
  private get table() {
    return this.db.getRepository(Projects);
  }
  list(ownerId: string) {
    return this.table.find({
      where: { ownerId },
      take: 100,
      order: { title: "ASC", id: "ASC" },
    });
  }
  find(ownerId: string, id: string) {
    return this.table.findOneBy({ ownerId, id });
  }
  async add(project: Project) {
    await this.table.insert(project);
  }
  async replace(
    ownerId: string,
    id: string,
    fields: Pick<Project, "title" | "description">,
  ) {
    await this.table.update({ ownerId, id }, fields);
  }
  async remove(ownerId: string, id: string) {
    return (await this.table.delete({ ownerId, id })).affected;
  }
}
