import { DataSource } from "typeorm";
import { randomBytes } from "node:crypto";
import { AuthService } from "../../api/services/AuthService";
import { UserRepository } from "../../api/repositories/UserRepository";
import { subject } from "../../auth/security";
import { ProjectRepository } from "../../api/repositories/ProjectRepository";
import { ProjectService } from "../../api/services/ProjectService";
export async function seed(db: DataSource) {
  const password = randomBytes(16).toString("hex");
  const username = "team_" + randomBytes(4).toString("hex");
  const { access_token } = await new AuthService(
    new UserRepository(db),
  ).register({ username, password });
  await new ProjectService(new ProjectRepository(db)).create(
    subject("Bearer " + access_token),
    { title: "Mentor matching", description: "Pair mentors with new hires" },
  );
  console.log("Local demo credentials", username, password);
}
