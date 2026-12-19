import logging

from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from backend.core.config import settings
from backend.core.security import hash_token
from backend.data_access.models import User
from backend.data_access.repositories import users as user_repo
from backend.data_access.session import get_db

__all__ = ["current_user", "get_db", "request_id"]

api_logger = logging.getLogger("backend.api.access")


def request_id(request: Request) -> str:
    return getattr(request.state, "request_id", "-")


_bearer = HTTPBearer(auto_error=False)


def current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer), db: Session = Depends(get_db)
) -> User:
    """The signed-in user, from `Authorization: Bearer <token>` (the token POST /auth/login returned).

    With AUTH_ENABLED=false no token is needed: every request is AUTH_DEFAULT_USERNAME.
    """
    if not settings.auth_enabled:
        user = user_repo.get_by_username(db, settings.auth_default_username)
        if user is None:
            raise HTTPException(status_code=500, detail="AUTH_DEFAULT_USERNAME is not a saved user")
        return user
    user = user_repo.get_by_token_hash(db, hash_token(credentials.credentials)) if credentials else None
    if user is None:
        raise HTTPException(status_code=401, detail="Not signed in", headers={"WWW-Authenticate": "Bearer"})
    return user
