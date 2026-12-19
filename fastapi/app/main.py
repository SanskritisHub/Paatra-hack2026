import asyncio
import contextlib
import time
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text

from app.api.v1 import auth, orchestrator
from app.config import settings
from app.core.database import engine
from app.paatra import api as paatra_api
from app.paatra import store as paatra_store
from app.paatra.ops import (
    channel_var,
    log_event,
    new_request_id,
    request_id_var,
    session_var,
)
from app.schemas.job import PitchRequest, PitchResponse
from app.services.agents import create_pitch


async def _purge_loop() -> None:
    while True:
        await asyncio.sleep(3600)
        n = paatra_store.purge_expired()
        log_event("retention", result_count=n)


@contextlib.asynccontextmanager
async def lifespan(_: FastAPI):
    paatra_store.init()  # creates tables and purges anything past the 60-day limit
    task = asyncio.create_task(_purge_loop())
    yield
    task.cancel()


app = FastAPI(title="Paatra API", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.web_origin],
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Content-Type", "Authorization"],
    allow_credentials=True,
    expose_headers=["X-Request-ID"],
)


@app.middleware("http")
async def request_log(request: Request, call_next):
    """Every request gets an ID and one timestamped log line (no bodies, no personal data)."""
    rid = new_request_id()
    request_id_var.set(rid)
    session_var.set("-")
    channel_var.set("-")
    t0 = time.perf_counter()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
    finally:
        # endpoints run in a worker thread, so read the session they identified from request.state
        session_var.set(getattr(request.state, "paatra_session", "-"))
        channel_var.set(getattr(request.state, "paatra_channel", "-"))
        path = request.url.path
        if path.startswith("/api/v1/whatsapp/twilio/"):
            path = "/api/v1/whatsapp/twilio/<secret>"
        log_event("request", method=request.method, path=path, status=status,
                  duration_ms=int((time.perf_counter() - t0) * 1000))
    response.headers["X-Request-ID"] = rid
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["Referrer-Policy"] = "no-referrer"
    return response


for router in (auth.router, orchestrator.router, paatra_api.router):
    app.include_router(router, prefix="/api/v1")


@app.get("/api/health")
def health():
    with engine.connect() as connection:
        connection.execute(text("SELECT 1"))
    return {"ok": True}


@app.post("/api/pitch")
def demo(data: PitchRequest) -> PitchResponse:
    """Public compatibility demo. Never calls a paid service."""
    return PitchResponse(pitch=create_pitch(data.idea))


# Production image only: serve the built web app from this origin, so the SameSite=Strict
# session cookie reaches /api/v1/paatra with no CORS. Mounted last: every /api route wins.
if settings.web_dist and (Path(settings.web_dist) / "index.html").is_file():
    app.mount("/", StaticFiles(directory=settings.web_dist, html=True), name="web")
