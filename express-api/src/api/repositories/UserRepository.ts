import { DataSource, QueryFailedError } from "typeorm";
import { Users, User } from "../models/User";
import { ApiError } from "../errors/ApiError";
export class UserRepository {
  constructor(private db: DataSource) {}
  find(username: string) {
    return this.db.getRepository(Users).findOneBy({ username });
  }
  async insert(user: User) {
    try {
      await this.db.getRepository(Users).insert(user);
    } catch (e) {
      if (
        e instanceof QueryFailedError &&
        (e.driverError.code === "23505" ||
          e.message.includes("UNIQUE constraint failed: users.username"))
      )
        throw new ApiError(409, "Username taken");
      throw e;
    }
  }
}
