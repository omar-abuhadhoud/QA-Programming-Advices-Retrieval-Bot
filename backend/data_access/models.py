from datetime import datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import Boolean, DateTime, ForeignKey, Index, Integer, String, Text, UniqueConstraint, false, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.core.embedding_contract import EMBEDDING_CONTRACT
from backend.data_access.base import Base

# videos.status: a video is only used for retrieval once it is READY
# (all its answers transcribed, or transcription not configured).
VIDEO_PROCESSING = "processing"
VIDEO_READY = "ready"
VIDEO_FAILED = "failed"

# question_intervals.transcription_status, tracked per question so a failed one can be retried alone.
TRANSCRIPTION_PENDING = "pending"
TRANSCRIPTION_COMPLETED = "completed"
TRANSCRIPTION_FAILED = "failed"


class User(Base):
    """A person who signs in to the web chat."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    first_name: Mapped[str] = mapped_column(String(100), nullable=False)
    last_name: Mapped[str] = mapped_column(String(100), nullable=False)

    questions: Mapped[list["UserQuestion"]] = relationship(back_populates="user")
    chat_sessions: Mapped[list["ChatSession"]] = relationship(back_populates="user", cascade="all, delete-orphan")


class ChatSession(Base):
    """One conversation in the web chat. A user has many; each will hold many messages."""

    __tablename__ = "chat_sessions"
    __table_args__ = (Index("ix_chat_sessions_user_id_updated_at", "user_id", "updated_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    # Empty until the first message; the UI shows a placeholder meanwhile.
    title: Mapped[str | None] = mapped_column(String(200))
    # Soft delete: hidden from the user but kept in the database.
    is_deleted: Mapped[bool] = mapped_column(Boolean, server_default=false(), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    # Drives the order of the sessions drawer (most recent first).
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    user: Mapped[User] = relationship(back_populates="chat_sessions")


class Video(Base):
    __tablename__ = "videos"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    youtube_video_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    url: Mapped[str] = mapped_column(Text, nullable=False)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(16), nullable=False, default=VIDEO_PROCESSING, server_default=VIDEO_PROCESSING)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    intervals: Mapped[list["QuestionInterval"]] = relationship(back_populates="video", cascade="all, delete-orphan")


class QuestionInterval(Base):
    __tablename__ = "question_intervals"
    __table_args__ = (UniqueConstraint("video_id", "start_seconds", name="uq_question_intervals_video_start"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    video_id: Mapped[int] = mapped_column(ForeignKey("videos.id", ondelete="CASCADE"), nullable=False)
    question_original: Mapped[str] = mapped_column(Text, nullable=False)
    start_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    end_seconds: Mapped[int | None] = mapped_column(Integer)
    embedding: Mapped[list[float] | None] = mapped_column(Vector(EMBEDDING_CONTRACT.dimension), nullable=True)
    # Text of the spoken answer between start_seconds and end_seconds.
    answer_transcript: Mapped[str | None] = mapped_column(Text)
    transcription_status: Mapped[str] = mapped_column(
        String(16), nullable=False, default=TRANSCRIPTION_PENDING, server_default=TRANSCRIPTION_PENDING
    )
    transcription_error: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    video: Mapped[Video] = relationship(back_populates="intervals")
    retrieval_results: Mapped[list["RetrievalResult"]] = relationship(back_populates="interval")


class UserQuestion(Base):
    __tablename__ = "user_questions"
    __table_args__ = (Index("ix_user_questions_user_id_asked_at", "user_id", "asked_at"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    # Nullable: questions asked before sign-in existed (and Telegram questions) have no user.
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    question_original: Mapped[str] = mapped_column(Text, nullable=False)
    asked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    user: Mapped[User | None] = relationship(back_populates="questions")
    retrieval_results: Mapped[list["RetrievalResult"]] = relationship(back_populates="user_question", cascade="all, delete-orphan")


class RetrievalResult(Base):
    __tablename__ = "retrieval_results"
    __table_args__ = (
        UniqueConstraint("user_question_id", "interval_id", name="uq_retrieval_results_question_interval"),
        Index("ix_retrieval_results_user_question_id_rank", "user_question_id", "rank"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_question_id: Mapped[int] = mapped_column(ForeignKey("user_questions.id", ondelete="CASCADE"), nullable=False)
    interval_id: Mapped[int] = mapped_column(ForeignKey("question_intervals.id", ondelete="CASCADE"), nullable=False)
    rank: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    user_question: Mapped[UserQuestion] = relationship(back_populates="retrieval_results")
    interval: Mapped[QuestionInterval] = relationship(back_populates="retrieval_results")
