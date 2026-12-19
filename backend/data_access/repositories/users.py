"""Queries on users (people who sign in to the web chat)."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.data_access.models import User


def get_by_username(db: Session, username: str) -> User | None:
    return db.scalar(select(User).where(User.username == username))

