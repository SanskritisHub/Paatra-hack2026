from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from app.core.database import database
from app.core.security import current_user, issue, passwords
from app.models import Tenant, User
from app.schemas.user import Login, Register, Token

router = APIRouter(prefix="/auth", tags=["accounts"])


@router.post("/register", status_code=201)
def register(data: Register, db=Depends(database)) -> Token:
    tenant = Tenant(name=data.workspace)
    db.add(tenant)
    db.flush()
    user = User(
        tenant_id=tenant.id,
        username=data.username,
        password_hash=passwords.hash(data.password.get_secret_value()),
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(409, "Username unavailable") from exc
    return Token(access_token=issue(user))


@router.post("/login")
def login(data: Login, db=Depends(database)) -> Token:
    user = db.scalar(select(User).where(User.username == data.username))
    if not user or not passwords.verify(
        data.password.get_secret_value(), user.password_hash
    ):
        raise HTTPException(401, "Invalid credentials")
    return Token(access_token=issue(user))


@router.get("/me")
def me(user: User = Depends(current_user)):
    return {"username": user.username, "tenant_id": user.tenant_id}
