from datetime import datetime, timezone

from fastapi import HTTPException
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert

from app.config import settings
from app.models import Usage


def reserve(db, tenant_id: int):
    """Atomically charge one attempt, including concurrent first requests."""
    month = datetime.now(timezone.utc).strftime("%Y-%m")
    insert = pg_insert if db.get_bind().dialect.name == "postgresql" else sqlite_insert
    stmt = insert(Usage).values(tenant_id=tenant_id, month=month, requests=1)
    stmt = stmt.on_conflict_do_update(
        index_elements=["tenant_id", "month"],
        set_={"requests": Usage.requests + 1},
        where=Usage.requests < settings.monthly_limit,
    )
    if db.execute(stmt.returning(Usage.requests)).scalar_one_or_none() is None:
        raise HTTPException(429, "Monthly quota reached")
