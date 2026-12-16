import { randomUUID } from "node:crypto";
import { UserRepository } from "../repositories/UserRepository";
import { hash, matches, token } from "../../auth/security";
import { Credentials } from "../controllers/requests/schemas";
import { ApiError } from "../errors/ApiError";
export class AuthService {
  constructor(private users: UserRepository) {}
  async register({ username, password }: Credentials) {
    const id = randomUUID();
    await this.users.insert({
      id,
      username,
      passwordHash: await hash(password),
    });
    return token(id);
  }
  async login({ username, password }: Credentials) {
    const user = await this.users.find(username);
    if (!user || !(await matches(password, user.passwordHash)))
      throw new ApiError(401, "Invalid credentials");
    return token(user.id);
  }
}
