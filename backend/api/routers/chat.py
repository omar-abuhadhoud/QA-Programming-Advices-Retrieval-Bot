"""The web chat.

POST /chat/sessions                       starts a session (a new, empty chat page); returns its id.
GET  /chat/sessions                       the user's sessions, metadata only (no turns).
GET  /chat/sessions/{session_id}/turns    a page of the session's turns, newest page first.
POST /chat                                the user's message in, the answer from the retrieved records out;
                                          the turn is saved in its session (a new one when none is given).

No login: every request acts as AUTH_DEFAULT_USERNAME.
"""

import logging
import time

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from backend.api.dependencies import current_user, get_db
from backend.api.schemas import (
    ChatRequest,
    ChatResponse,
    ChatSessionResponse,
    ChatSourceResponse,
    ChatTurnResponse,
    ChatTurnsPage,
)
from backend.business.answer_generation import moment_link
from backend.business.chat import reply_to_message
from backend.core.config import settings
from backend.data_access.models import ChatSession, User
from backend.data_access.repositories import chat as chat_repo
from backend.integrations.embeddings import get_embedder
from backend.integrations.llm import get_language_model

router = APIRouter(tags=["chat"])
logger = logging.getLogger(__name__)


@router.post("/chat/sessions", response_model=ChatSessionResponse, status_code=status.HTTP_201_CREATED)
def create_chat_session(user: User = Depends(current_user), db: Session = Depends(get_db)) -> ChatSession:
    session = chat_repo.create_session(db, user.id)
    db.commit()
    return session


@router.get("/chat/sessions", response_model=list[ChatSessionResponse])
def list_chat_sessions(
    sort_by: Literal["last_active_at", "created_at"] = "last_active_at",
    order: Literal["desc", "asc"] = "desc",
    offset: int = Query(default=0, ge=0),
    q: str = Query(default="", max_length=200),
    limit: int = Query(default=20, ge=1, le=100),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> list[ChatSession]:
    return chat_repo.list_sessions(db, user.id, sort_by=sort_by, descending=order == "desc", limit=limit, offset=offset, q=q)


@router.get("/chat/sessions/{session_id}", response_model=ChatSessionResponse)
def get_chat_session(
    session_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)
) -> ChatSession:
    return _session_or_404(db, user, session_id)


@router.get("/chat/sessions/{session_id}/turns", response_model=ChatTurnsPage)
def list_chat_turns(
    session_id: int,
    before: int | None = Query(default=None, description="Load the turns older than this turn id (next_before)."),
    limit: int = Query(default=10, ge=1, le=50),
    user: User = Depends(current_user),
    db: Session = Depends(get_db),
) -> ChatTurnsPage:
    _session_or_404(db, user, session_id)
    # One extra row tells whether an older page exists.
    newest_first = chat_repo.list_turns_before(db, session_id, before_id=before, limit=limit + 1)
    page = newest_first[:limit]
    return ChatTurnsPage(
        turns=[ChatTurnResponse.model_validate(turn, from_attributes=True) for turn in reversed(page)],
        next_before=page[-1].id if len(newest_first) > limit else None,
    )


@router.post("/chat", response_model=ChatResponse)
def chat(payload: ChatRequest, user: User = Depends(current_user), db: Session = Depends(get_db)) -> ChatResponse:
    model = get_language_model()
    if model is None:
        raise HTTPException(status_code=503, detail="No language model is configured (LLM_PROVIDER)")
    # A new session is only committed with its first turn: a failed answer leaves no empty session behind.
    if payload.session_id is None:
        session = chat_repo.create_session(db, user.id)
    else:
        session = _session_or_404(db, user, payload.session_id)
    # Newest first from the repository; the model reads them oldest first.
    earlier = chat_repo.list_turns_before(db, session.id, before_id=None, limit=settings.chat_history_turns)
    history = [(turn.question, turn.answer) for turn in reversed(earlier)]
    started_at = time.perf_counter()
    try:
        reply = reply_to_message(
            db,
            payload.message,
            get_embedder(),
            model,
            top_k=settings.chat_top_k,
            max_tokens=settings.chat_max_tokens,
            reasoning_effort=payload.config.reasoning_effort,
            history=history,
        )
    except RuntimeError as exc:
        logger.exception("event=chat_failed message=%r", payload.message)
        raise HTTPException(status_code=502, detail=f"Could not answer: {exc}") from exc
    response = ChatResponse(
        session_id=session.id,
        answer=reply.answer,
        sources=[
            ChatSourceResponse(
                interval_id=item.interval.id,
                question=item.interval.question_original,
                video_title=item.interval.video.title,
                url=moment_link(item.interval),
                start_seconds=item.interval.start_seconds,
                semantic_score=item.semantic_score,
            )
            for item in reply.sources
        ],
    )
    chat_repo.add_turn(db, session, payload.message, reply.answer, sources=[item.model_dump() for item in response.sources])
    db.commit()
    logger.info(
        "event=chat_answered session_id=%s history_turns=%s sources=%s reasoning_effort=%s elapsed_ms=%.2f",
        session.id,
        len(history),
        len(reply.sources),
        payload.config.reasoning_effort or settings.llm_reasoning_effort or None,
        (time.perf_counter() - started_at) * 1000,
    )
    return response


def _session_or_404(db: Session, user: User, session_id: int) -> ChatSession:
    session = chat_repo.get_session(db, user.id, session_id)
    if session is None:
        raise HTTPException(status_code=404, detail="Chat session not found")
    return session
