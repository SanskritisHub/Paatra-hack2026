import { EntitySchema } from "typeorm";
export interface User {
  id: string;
  username: string;
  passwordHash: string;
}
export const Users = new EntitySchema<User>({
  name: "User",
  tableName: "users",
  columns: {
    id: { type: String, primary: true },
    username: { type: String, unique: true },
    passwordHash: { type: String },
  },
});
