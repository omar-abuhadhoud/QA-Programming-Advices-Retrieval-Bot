"""Queries on question_intervals (the timestamped questions taken from video descriptions)."""

from collections.abc import Iterable, Sequence

from sqlalchemy import Row, func, select
from sqlalchemy.orm import Session, joinedload

from backend.data_access.models import VIDEO_READY, QuestionInterval, Video


def nearest_by_embedding(db: Session, embedding: list[float], limit: int) -> Sequence[Row]:
    """Rows of (id, semantic_score), closest first by cosine distance. Only videos that are ready."""
    distance = QuestionInterval.embedding.cosine_distance(embedding)
    return db.execute(
        select(QuestionInterval.id, (1 - distance).label("semantic_score"))
        .join(Video, QuestionInterval.video_id == Video.id)
        .where(Video.status == VIDEO_READY)
        .order_by(distance)
        .limit(limit)
    ).all()


def get_many_with_video(db: Session, interval_ids: list[int]) -> Iterable[QuestionInterval]:
    return db.scalars(
        select(QuestionInterval)
        .options(joinedload(QuestionInterval.video))
        .where(QuestionInterval.id.in_(interval_ids))
    )


def list_for_video(db: Session, video_id: int) -> Iterable[QuestionInterval]:
    return db.scalars(select(QuestionInterval).where(QuestionInterval.video_id == video_id))


def list_all(db: Session) -> list[QuestionInterval]:
    return list(db.scalars(select(QuestionInterval).order_by(QuestionInterval.id)))


def count_missing_embeddings(db: Session) -> int:
    return db.scalar(select(func.count(QuestionInterval.id)).where(QuestionInterval.embedding.is_(None))) or 0
