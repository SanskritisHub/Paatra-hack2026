from datetime import datetime, timedelta, timezone

import jwt
from fastapi import Depends, HTTPException
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from pwdlib import PasswordHash

from app.config import settings
from app.core.database import database
from app.models import User

passwords = PasswordHash.recommended()
bearer = HTTPBearer()
key = settings.jwt_secret.get_secret_value()


def issue(user):
    return jwt.encode(
        {"sub": str(user.id), "exp": datetime.now(timezone.utc) + timedelta(hours=1)},
        key,
        algorithm="HS256",
    )


def current_user(
    token: HTTPAuthorizationCredentials = Depends(bearer), db=Depends(database)
) -> User:
    try:
        payload = jwt.decode(
            token.credentials,
            key,
            algorithms=["HS256"],
            options={"require": ["sub", "exp"]},
        )
        user = db.get(User, int(payload["sub"]))
        if user:
            return user
    except (jwt.InvalidTokenError, ValueError):
        pass
    raise HTTPException(401, "Invalid or expired token")
