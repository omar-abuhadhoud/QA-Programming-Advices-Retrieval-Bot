import logging

from fastapi import Depends, HTTPException, Request
from sqlalchemy.orm import Session

from backend.core.config import settings
from backend.data_access.models import User
from backend.data_access.repositories import users as user_repo
from backend.data_access.session import get_db

__all__ = ["current_user", "get_db", "request_id"]

api_logger = logging.getLogger("backend.api.access")


def request_id(request: Request) -> str:
    return getattr(request.state, "request_id", "-")


def current_user(db: Session = Depends(get_db)) -> User:
    """shortcut: no login, every request acts as AUTH_DEFAULT_USERNAME; add real sign-in before sharing the API."""
    user = user_repo.get_by_username(db, settings.auth_default_username)
    if user is None:
        raise HTTPException(status_code=500, detail="AUTH_DEFAULT_USERNAME is not a saved user")
    return user
