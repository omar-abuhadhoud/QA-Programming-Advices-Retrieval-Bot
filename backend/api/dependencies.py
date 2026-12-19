from hmac import compare_digest
import logging

from fastapi import Depends, Header, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from backend.core.config import settings
from backend.core.security import hash_token
from backend.data_access.models import User
from backend.data_access.repositories import users as user_repo
from backend.data_access.session import get_db

__all__ = ["current_user", "get_db", "request_id", "require_api_key"]

api_logger = logging.getLogger("backend.api.access")


def request_id(request: Request) -> str:
    return getattr(request.state, "request_id", "-")


def require_api_key(request: Request, x_api_key: str = Header(default="")) -> None:
    if not settings.api_key:
        api_logger.error(
            "event=api_key_not_configured request_id=%s path=%s",
            request_id(request),
            request.url.path,
        )
        raise HTTPException(status_code=500, detail="API_KEY is not configured")

    if not x_api_key or not compare_digest(x_api_key, settings.api_key):
        client_host = request.client.host if request.client else "-"
        api_logger.warning(
            "event=api_key_invalid request_id=%s path=%s client=%s",
            request_id(request),
            request.url.path,
            client_host,
        )
        raise HTTPException(status_code=401, detail="Invalid API key")


_bearer = HTTPBearer(auto_error=False)


def current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(_bearer), db: Session = Depends(get_db)
) -> User:
    """The signed-in user, from `Authorization: Bearer <token>` (the token POST /auth/login returned)."""
    user = user_repo.get_by_token_hash(db, hash_token(credentials.credentials)) if credentials else None
    if user is None:
        raise HTTPException(status_code=401, detail="Not signed in", headers={"WWW-Authenticate": "Bearer"})
    return user
