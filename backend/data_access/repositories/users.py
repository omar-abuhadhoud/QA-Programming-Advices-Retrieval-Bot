"""Queries on users (people who sign in to the web chat)."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.data_access.models import User, UserToken


def get_by_username(db: Session, username: str) -> User | None:
    return db.scalar(select(User).where(User.username == username))


def get_by_id(db: Session, user_id: int) -> User | None:
    return db.get(User, user_id)


def add_token(db: Session, user: User, token_hash: str) -> None:
    db.add(UserToken(user_id=user.id, token_hash=token_hash))


def get_by_token_hash(db: Session, token_hash: str) -> User | None:
    return db.scalar(select(User).join(UserToken).where(UserToken.token_hash == token_hash))
