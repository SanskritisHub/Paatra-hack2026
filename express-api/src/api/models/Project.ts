import { EntitySchema } from "typeorm";
export interface Project {
  id: string;
  ownerId: string;
  title: string;
  description: string;
}
export const Projects = new EntitySchema<Project>({
  name: "Project",
  tableName: "projects",
  columns: {
    id: { type: String, primary: true },
    ownerId: { type: String },
    title: { type: String },
    description: { type: String },
  },
  indices: [{ columns: ["ownerId"], name: "projects_owner" }],
  foreignKeys: [
    {
      target: "User",
      columnNames: ["ownerId"],
      referencedColumnNames: ["id"],
      onDelete: "CASCADE",
    },
  ],
});
