# Express + TypeScript hackathon API

A layered REST starter inspired by [w3tecch](https://github.com/w3tecch/express-typescript-boilerplate).
Uses Express 5 routers, explicit constructor injection, TypeORM EntitySchema and Zod.
No decorator configuration or external identity provider is required.

## Run locally

Use Node 24 LTS and npm. From the extracted directory run

```sh
npm ci
node setup.cjs
npm run dev
```

Run setup only once. It creates a private .env with independent signing and database secrets.
Without setup the local signing key changes on restart. The default single-process
SQL.js database persists to starter.sqlite. Development startup applies migrations.
Open http://localhost:8000/docs/ for Swagger UI and /openapi.json for the specification.

### First request

1. In Swagger, POST /api/v1/auth/register with a unique lowercase username and a
   password of 12–128 characters. Example for local testing
   `{"username":"team_42","password":"change-this-test-password"}`.
2. Copy access_token into Authorize. Tokens last one hour. POST /api/v1/auth/login
   accepts the same credentials and issues a new token.
3. POST /api/v1/projects with `{"title":"Mentor matching","description":"Pair new hires with mentors"}`.
   Copy the returned id. GET /api/v1/projects lists the signed-in user's first 100 projects.
   Use GET, PUT or DELETE on /api/v1/projects/{id}. PUT replaces both fields.
4. The React and Expo sample calls POST /api/pitch with `{"idea":"Mentor matching"}`
   and receives a local template. GET /api/health checks the database.
   Both are public. The sample UI does not implement the protected project features.
   Use http://localhost:5173 for web or change WEB_ORIGIN. For physical phones use a
   trusted network and set EXPO_PUBLIC_API_URL to your computer's LAN address.

## PostgreSQL

Stop the local API first. With .env created, run `docker compose up --build`.
Compose starts PostgreSQL 16 and a single API container on localhost:8000,
applies migrations and retains database files in a named volume after
`docker compose down`. Keep DB_PASSWORD unchanged after initialization.
For an existing PostgreSQL database set DATABASE_URL in .env and run
`npm run build`, `npm run migrate`, then `npm start`.
Production requires DATABASE_URL and a persistent random JWT_SECRET.
Use one migration process before starting additional replicas.

## Engineering workflow

| Location | Role |
|---|---|
| src/app.ts and src/env.ts | Process lifecycle and validated configuration |
| src/loaders | Data source, HTTP middleware, Swagger and dependency wiring |
| src/api/controllers | HTTP handlers, request validation and response mapping |
| src/api/services | Account, project and pitch logic |
| src/api/repositories and models | Owner-scoped queries and TypeORM definitions |
| src/api/middlewares and errors | JSON validation and error responses |
| src/auth and src/lib | scrypt passwords, signed tokens and structured logs |
| src/database | Migrations, CLI and demo records |

For a new resource follow Project from model to repository, service and controller.
Register models and migrations in loaders/database.ts and wire services in
loaders/express.ts. Update loaders/swagger.ts and add isolation tests.
Use npm run check for static checks, npm test for a build and isolated tests,
and node test/smoke.mjs against the running local API with default settings.
Run npm run format before committing. CI uses GitHub Actions.

After building and migrating, npm run seed creates a new development account
and project and prints its generated credentials. Keep these out of shared logs.
npm run rollback reverses the last migration and may drop tables. Back up first.

## Deployment review

Registration is open. Review enrollment, TLS, secret rotation, session revocation,
logging, database backups and monitoring before external use. Login and registration
share a per-process IP limit of 20 attempts per minute. Configure trusted proxies
and shared rate limiting for multi-instance deployments. Restrict documentation
access as appropriate. Use PostgreSQL for concurrent servers.
