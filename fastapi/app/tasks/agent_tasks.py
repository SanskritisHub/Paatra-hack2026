import logging

from app.config import settings
from app.core.database import Session
from app.models import Job
from app.providers.openai import generate
from app.services.agents import ProviderUnavailable, create_pitch


def run_job(job_id: str):
    with Session() as db:
        job = db.get(Job, job_id)
        if not job or job.status != "queued":
            return
        job.status = "running"
        db.commit()
        try:
            job.result = create_pitch(job.idea, generate if settings.use_ai else None)
            job.status = "completed"
        except ProviderUnavailable:
            logging.warning("Generation failed for job %s", job_id)
            job.status = "failed"
        db.commit()
