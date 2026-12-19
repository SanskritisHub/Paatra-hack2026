# FastAPI SaaS starter for hackathon teams

A text-generation example inspired by the layout of [TrixlyAI's FastAPI template](https://github.com/TrixlyAI/saas-boiler-plate-template-fastapi).
Everything, including Paatra's family sessions, lives in the database named by `DATABASE_URL`:
PostgreSQL in Docker by default, or a SQLite file without Docker.
Both use the same SQLAlchemy models and Alembic migrations.

## Local setup with Python 3.12

Run these commands from the extracted folder. On Windows PowerShell use
`.venv\Scripts\Activate.ps1` in place of the source command.

```sh
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements-dev.txt
python scripts/setup_env.py
docker compose up -d db          # PostgreSQL on 127.0.0.1:5432; data stays in a named volume
alembic upgrade head
uvicorn app.main:app --reload
```

The setup script creates .env once, with separate signing and database secrets, and a
`DATABASE_URL` for the Docker database. Keep .env private. If you skip setup, the
development signing key changes on restart. Without Docker, set
`DATABASE_URL=sqlite:///./starter.db` in .env instead and skip the `docker compose` line.
The database must be running before uvicorn starts.

Tests never use that database: `tests/conftest.py` points them at a throwaway SQLite file.
To also run the store tests on PostgreSQL, set `TEST_POSTGRES_URL` to the `DATABASE_URL`
value. They run in a temporary schema that is dropped afterwards.
Visit http://127.0.0.1:8000/docs. In a second activated terminal run
`python scripts/demo.py` to create a fresh demo workspace, submit a job and print the result.
Each run stores a new account and one job. Use synthetic data.

## Docker Compose with PostgreSQL

Install Docker Compose v2. Run `python scripts/setup_env.py` once if .env is missing.
To run the API in a container too, stop any local API occupying port 8000 and run
`docker compose up --build` (or set `API_PORT` to use another port).
Compose uses the generated hex password and a named database volume. It overrides
DATABASE_URL, waits for PostgreSQL and migrates before starting a single API container.
The image includes ffmpeg for voice notes. Question audio and logs go to the named volumes
`audio_cache` and `logs`. Use `docker compose down` to stop it. The volumes persist between
runs; `docker compose down -v` deletes them, **including every stored family session**.
Changing DB_PASSWORD after initialization does not rotate an existing database password.

## Try the API in Swagger

1. POST /api/v1/auth/register creates a new isolated workspace. Use a unique lowercase
   username and a password of 12–128 characters. Example payload for local testing only
   `{"username":"team_17","workspace":"Team 17","password":"change-this-demo-123"}`.
2. Copy access_token into the Authorize dialog. Tokens expire after one hour.
   POST /api/v1/auth/login accepts username and password for a replacement.
   GET /api/v1/auth/me returns the current identity and workspace ID.
3. POST /api/v1/jobs with `{"idea":"Help new employees find a mentor"}` returns
   HTTP 202 and an id. GET /api/v1/jobs/{job_id} returns queued, running, completed
   or failed. Read result when completed. Other workspaces receive HTTP 404.
4. GET /api/health checks database connectivity. The existing React and Expo apps
   use POST /api/pitch on port 8000 for a public template response. To show live AI in
   those apps, add login, send the bearer token to the jobs API and poll for completion.
   Keep provider secrets on the server. WEB_ORIGIN defaults to http://localhost:5173.

## Enable OpenAI

Default jobs use a local template. Set USE_AI=true, OPENAI_API_KEY and OPENAI_MODEL
in .env and restart the server or recreate the API container. Only send approved data.
Live calls incur charges. MONTHLY_LIMIT counts accepted jobs per workspace per UTC month,
including failed attempts. The counter is an atomic database operation. It does not
process payments or cap total spending across accounts.

## Extension guide

| Location | Responsibility |
|---|---|
| app/main.py and app/config.py | Application wiring, CORS and environment settings |
| app/api/v1 | Account and job HTTP endpoints |
| app/core | Database sessions, Argon2 hashing, signed JWTs and usage accounting |
| app/models and app/schemas | SQLAlchemy tables and Pydantic input/output types |
| app/services and app/providers | Pitch logic and OpenAI Responses API integration |
| app/tasks | Job execution using FastAPI BackgroundTasks |
| alembic/versions | Reviewed schema changes |
| scripts and tests/api | Developer utilities and integration checks |

To add a table, import its model in app/models/__init__.py, run
`alembic revision --autogenerate -m add_feature`, review the script, then run
`alembic upgrade head`. Scope every tenant query to the authenticated user's tenant.
Use `python -m pytest -q`, `ruff check app scripts tests` and `alembic check`.
With the default API running, Node 24 users can run `node tests/smoke.mjs`.

## Deployment boundaries

Use this for development on a trusted network. Registration is open and creates one
owner per workspace. Add controlled onboarding, membership roles, rate limits,
token revocation and organization-wide spend limits before public access.
Set APP_ENV=production with a persistent random JWT_SECRET, terminate TLS,
review dependencies, manage secrets, configure backups and limit retention of
stored ideas and results. Use a durable queue for retryable production tasks.
An interrupted process can leave jobs queued or running. Run migrations once
per deployment before scaling replicas. Voice processing and payment collection
are outside this example.

### Corporate certificate authorities

If pip inside Docker reports a certificate verification error and the host trusts
your organization’s CA, build with a temporary trusted PEM bundle. On Linux, for example,

```sh
docker build --secret id=ca,src=/etc/ssl/certs/ca-certificates.crt -t fastapi-saas-api .
docker compose -p fastapi-saas up --no-build
```

The optional mount lasts only for the package installation step. Runtime access
to external APIs through a corporate proxy may require separate trust configuration.
