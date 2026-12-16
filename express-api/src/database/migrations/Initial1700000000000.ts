import type { MigrationInterface, QueryRunner } from "typeorm";
export class Initial1700000000000 implements MigrationInterface {
  async up(q: QueryRunner) {
    await q.query(
      'CREATE TABLE users (id varchar PRIMARY KEY, username varchar UNIQUE NOT NULL, "passwordHash" varchar NOT NULL)',
    );
    await q.query(
      'CREATE TABLE projects (id varchar PRIMARY KEY, "ownerId" varchar NOT NULL REFERENCES users(id) ON DELETE CASCADE, title varchar NOT NULL, description varchar NOT NULL)',
    );
    await q.query('CREATE INDEX projects_owner ON projects ("ownerId")');
  }
  async down(q: QueryRunner) {
    await q.query("DROP TABLE projects");
    await q.query("DROP TABLE users");
  }
}
