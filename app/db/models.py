from datetime import datetime

from pgvector.sqlalchemy import Vector
from sqlalchemy import CheckConstraint, DateTime, Float, ForeignKey, Index, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.embedding_contract import EMBEDDING_CONTRACT
from app.db.base import Base


class User(Base):
    __tablename__ = "users"
    __table_args__ = (UniqueConstraint("source", "external_user_id", name="uq_users_source_external_user_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source: Mapped[str] = mapped_column(String(32), nullable=False)
    external_user_id: Mapped[str] = mapped_column(String(128), nullable=False)
    telegram_chat_id: Mapped[str | None] = mapped_column(String(128))
    username: Mapped[str | None] = mapped_column(String(255))
    first_name: Mapped[str | None] = mapped_column(String(255))
    last_name: Mapped[str | None] = mapped_column(String(255))
    language_code: Mapped[str | None] = mapped_column(String(16))
    first_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    last_seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    questions: Mapped[list["UserQuestion"]] = relationship(back_populates="user", cascade="all, delete-orphan")


class Video(Base):
    __tablename__ = "videos"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    youtube_video_id: Mapped[str] = mapped_column(String(32), nullable=False, unique=True)
    title: Mapped[str] = mapped_column(Text, nullable=False)
    url: Mapped[str] = mapped_column(Text, nullable=False)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    description: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    intervals: Mapped[list["QuestionInterval"]] = relationship(back_populates="video", cascade="all, delete-orphan")


class QuestionInterval(Base):
    __tablename__ = "question_intervals"
    __table_args__ = (UniqueConstraint("video_id", "start_seconds", name="uq_question_intervals_video_start"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    video_id: Mapped[int] = mapped_column(ForeignKey("videos.id", ondelete="CASCADE"), nullable=False)
    question_original: Mapped[str] = mapped_column(Text, nullable=False)
    question_normalized: Mapped[str] = mapped_column(Text, nullable=False)
    start_seconds: Mapped[int] = mapped_column(Integer, nullable=False)
    end_seconds: Mapped[int | None] = mapped_column(Integer)
    embedding: Mapped[list[float] | None] = mapped_column(Vector(EMBEDDING_CONTRACT.dimension), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    video: Mapped[Video] = relationship(back_populates="intervals")
    retrieval_results: Mapped[list["RetrievalResult"]] = relationship(back_populates="interval")


class UserQuestion(Base):
    __tablename__ = "user_questions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    question_original: Mapped[str] = mapped_column(Text, nullable=False)
    question_normalized: Mapped[str] = mapped_column(Text, nullable=False)
    embedding: Mapped[list[float]] = mapped_column(Vector(EMBEDDING_CONTRACT.dimension), nullable=False)
    asked_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    user: Mapped[User] = relationship(back_populates="questions")
    retrieval_results: Mapped[list["RetrievalResult"]] = relationship(back_populates="user_question", cascade="all, delete-orphan")
    feedback: Mapped[list["QuestionFeedback"]] = relationship(back_populates="user_question", cascade="all, delete-orphan")


class RetrievalResult(Base):
    __tablename__ = "retrieval_results"
    __table_args__ = (UniqueConstraint("user_question_id", "interval_id", name="uq_retrieval_results_question_interval"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_question_id: Mapped[int] = mapped_column(ForeignKey("user_questions.id", ondelete="CASCADE"), nullable=False)
    interval_id: Mapped[int] = mapped_column(ForeignKey("question_intervals.id", ondelete="CASCADE"), nullable=False)
    rank: Mapped[int] = mapped_column(Integer, nullable=False)
    semantic_score: Mapped[float] = mapped_column(Float, nullable=False)
    final_score: Mapped[float] = mapped_column(Float, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)

    user_question: Mapped[UserQuestion] = relationship(back_populates="retrieval_results")
    interval: Mapped[QuestionInterval] = relationship(back_populates="retrieval_results")


class QuestionFeedback(Base):
    __tablename__ = "question_feedback"
    __table_args__ = (
        CheckConstraint("score BETWEEN 1 AND 5", name="ck_question_feedback_score_1_5"),
        UniqueConstraint("user_question_id", "user_id", name="uq_question_feedback_question_user"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_question_id: Mapped[int] = mapped_column(ForeignKey("user_questions.id", ondelete="CASCADE"), nullable=False)
    user_id: Mapped[int] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    score: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False)

    user_question: Mapped[UserQuestion] = relationship(back_populates="feedback")
    user: Mapped[User] = relationship()


class RateLimitEvent(Base):
    __tablename__ = "rate_limit_events"
    __table_args__ = (
        Index("ix_rate_limit_events_route_scope_key_created", "route", "scope", "key", "created_at"),
        Index("ix_rate_limit_events_created_at", "created_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    route: Mapped[str] = mapped_column(String(128), nullable=False)
    scope: Mapped[str] = mapped_column(String(32), nullable=False)
    key: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)


class EmbeddingConfiguration(Base):
    __tablename__ = "embedding_configuration"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    fingerprint: Mapped[str] = mapped_column(String(64), nullable=False, unique=True)
    model_id: Mapped[str] = mapped_column(String(255), nullable=False)
    model_revision: Mapped[str] = mapped_column(String(64), nullable=False)
    tei_version: Mapped[str] = mapped_column(String(32), nullable=False)
    tei_image_digest: Mapped[str] = mapped_column(String(80), nullable=False)
    dimension: Mapped[int] = mapped_column(Integer, nullable=False)
    normalize: Mapped[bool] = mapped_column(nullable=False)
    pooling: Mapped[str] = mapped_column(String(32), nullable=False)
    dtype: Mapped[str] = mapped_column(String(32), nullable=False)
    max_input_length: Mapped[int] = mapped_column(Integer, nullable=False)
    truncate: Mapped[bool] = mapped_column(nullable=False)
    server_auto_truncate: Mapped[bool] = mapped_column(nullable=False)
    instruction: Mapped[str | None] = mapped_column(Text)
    preprocessing_version: Mapped[str] = mapped_column(String(128), nullable=False)
    similarity_metric: Mapped[str] = mapped_column(String(32), nullable=False)
    max_batch_tokens: Mapped[int] = mapped_column(Integer, nullable=False)
    max_client_batch_size: Mapped[int] = mapped_column(Integer, nullable=False)
    max_concurrent_requests: Mapped[int] = mapped_column(Integer, nullable=False)
    requested_max_batch_requests: Mapped[int] = mapped_column(Integer, nullable=False)
    effective_max_batch_requests: Mapped[int] = mapped_column(Integer, nullable=False)
    rayon_num_threads: Mapped[int] = mapped_column(Integer, nullable=False)
    omp_num_threads: Mapped[int] = mapped_column(Integer, nullable=False)
    mkl_num_threads: Mapped[int] = mapped_column(Integer, nullable=False)
    tokenization_workers: Mapped[int] = mapped_column(Integer, nullable=False)
    ready: Mapped[bool] = mapped_column(nullable=False, server_default="false")
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )
