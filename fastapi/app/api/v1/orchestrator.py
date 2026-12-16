from uuid import uuid4

from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException
from sqlalchemy import select

from app.core.billing import reserve
from app.core.database import database
from app.core.security import current_user
from app.models import Job, User
from app.schemas.job import JobResponse, PitchRequest
from app.tasks.agent_tasks import run_job

router = APIRouter(prefix="/jobs", tags=["generation"])


@router.post("", status_code=202)
def submit(
    data: PitchRequest,
    tasks: BackgroundTasks,
    user: User = Depends(current_user),
    db=Depends(database),
) -> JobResponse:
    reserve(db, user.tenant_id)
    job = Job(
        id=str(uuid4()), tenant_id=user.tenant_id, idea=data.idea, status="queued"
    )
    db.add(job)
    db.commit()
    tasks.add_task(run_job, job.id)
    return JobResponse.model_validate(job, from_attributes=True)


@router.get("/{job_id}")
def get_job(
    job_id: str, user: User = Depends(current_user), db=Depends(database)
) -> JobResponse:
    job = db.scalar(
        select(Job).where(Job.tenant_id == user.tenant_id, Job.id == job_id)
    )
    if not job:
        raise HTTPException(404, "Job not found")
    return JobResponse.model_validate(job, from_attributes=True)
