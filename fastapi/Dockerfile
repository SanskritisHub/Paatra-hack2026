FROM python:3.12-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
# ffmpeg converts browser and WhatsApp voice notes to WAV for speech-to-text
RUN apt-get update && apt-get install -y --no-install-recommends ffmpeg && rm -rf /var/lib/apt/lists/*
WORKDIR /srv
COPY requirements.txt .
RUN --mount=type=secret,id=ca,target=/etc/ssl/certs/ca-certificates.crt pip install --no-cache-dir -r requirements.txt && useradd -m starter && mkdir -p data/audio_cache logs && chown -R starter /srv
COPY --chown=starter app app
COPY --chown=starter alembic alembic
COPY --chown=starter alembic.ini .
COPY --chown=starter data/*.yaml data/
USER starter
CMD ["sh","-c","alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port 8000"]
