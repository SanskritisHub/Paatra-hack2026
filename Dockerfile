# Production image (Railway, or any container host): the web app and the API in one container, on one
# origin, so the SameSite=Strict session cookie works with no CORS. Railway builds this file automatically.
# Local development keeps using fastapi/Dockerfile and fastapi/docker-compose.yml.
#
# Try it locally (see docs/docs-back/13-deployment-railway.md):
#   docker build -t paatra .
#   docker run --rm -p 8000:8000 --env-file fastapi/.env -e WEB_ORIGIN=http://localhost:8000 paatra

# 1. Web app -> /web/dist
FROM node:22-slim AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY web/ ./
RUN npm run build

# 2. API, which also serves the web app at /
FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 WEB_DIST=/srv/web
# ffmpeg converts browser and WhatsApp voice notes to WAV for speech-to-text
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*
WORKDIR /srv
COPY fastapi/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd -m starter && mkdir -p data/audio_cache logs && chown -R starter /srv
COPY --chown=starter fastapi/app app
COPY --chown=starter fastapi/alembic alembic
COPY --chown=starter fastapi/alembic.ini .
COPY --chown=starter fastapi/data/*.yaml data/
COPY --chown=starter --from=web /web/dist web
USER starter
# Railway sets PORT; elsewhere it is 8000. Migrations finish before the server takes traffic.
CMD ["sh", "-c", "alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
