"""POST /auth/login: username and password in, a login token out (one per login, no expiry for now)."""

import logging

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from backend.api.dependencies import get_db
from backend.api.schemas import LoginRequest, LoginResponse
from backend.core.security import hash_token, new_token, verify_password
from backend.data_access.repositories import users as user_repo

router = APIRouter(tags=["auth"])
logger = logging.getLogger(__name__)


@router.post("/auth/login", response_model=LoginResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> LoginResponse:
    user = user_repo.get_by_username(db, payload.username)
    if user is None or not verify_password(payload.password, user.hashed_password):
        logger.warning("event=login_failed username=%r", payload.username)
        # Same answer for an unknown user and a wrong password.
        raise HTTPException(status_code=401, detail="Wrong username or password")
    token = new_token()
    user_repo.add_token(db, user, hash_token(token))
    db.commit()
    logger.info("event=login_succeeded user_id=%s", user.id)
    return LoginResponse(token=token, user_id=user.id, first_name=user.first_name, last_name=user.last_name)
