"""Queries on chat sessions and their turns."""

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.data_access.models import ChatSession, ChatTurn

SESSION_SORT_COLUMNS = {"last_active_at": ChatSession.last_active_at, "created_at": ChatSession.created_at}


def list_sessions(
    db: Session, user_id: int, *, sort_by: str, descending: bool, limit: int,
    offset: int = 0, q: str = "",
) -> list[ChatSession]:
    column = SESSION_SORT_COLUMNS[sort_by]
    order = [column.desc(), ChatSession.id.desc()] if descending else [column.asc(), ChatSession.id.asc()]
    query = select(ChatSession).where(ChatSession.user_id == user_id, ChatSession.is_deleted.is_(False))
    if q.strip():
        query = query.where(ChatSession.title.icontains(q.strip(), autoescape=True))
    return list(db.scalars(query.order_by(*order).offset(offset).limit(limit)))


def create_session(db: Session, user_id: int) -> ChatSession:
    session = ChatSession(user_id=user_id)
    db.add(session)
    db.flush()
    db.refresh(session)
    return session


def get_session(db: Session, user_id: int, session_id: int) -> ChatSession | None:
    """The user's live session, or None (unknown, someone else's, or deleted)."""
    return db.scalar(
        select(ChatSession).where(
            ChatSession.id == session_id, ChatSession.user_id == user_id, ChatSession.is_deleted.is_(False)
        )
    )


def add_turn(db: Session, session: ChatSession, question: str, answer: str, *, sources: list[dict]) -> ChatTurn:
    turn = ChatTurn(session_id=session.id, question=question, answer=answer, sources=sources)
    db.add(turn)
    session.last_active_at = func.now()
    if session.title is None:
        session.title = question.strip()[:200]
    db.flush()
    return turn


def list_turns_before(db: Session, session_id: int, *, before_id: int | None, limit: int) -> list[ChatTurn]:
    """Up to `limit` turns older than `before_id` (the newest ones without it), newest first.

    Paging by turn id, not by offset: turns sent after the first page was
    loaded have bigger ids, so they never shift the older pages.
    """
    query = select(ChatTurn).where(ChatTurn.session_id == session_id)
    if before_id is not None:
        query = query.where(ChatTurn.id < before_id)
    return list(db.scalars(query.order_by(ChatTurn.id.desc()).limit(limit)))
