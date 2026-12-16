from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import text

from app.api.v1 import auth, orchestrator
from app.config import settings
from app.core.database import engine
from app.schemas.job import PitchRequest, PitchResponse
from app.services.agents import create_pitch

app = FastAPI(title="Hackathon AI API", version="1.0.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=[settings.web_origin],
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type", "Authorization"],
)
for router in (auth.router, orchestrator.router):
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
