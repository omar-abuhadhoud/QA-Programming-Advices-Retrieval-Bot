"""Queries on question_intervals (the timestamped questions taken from video descriptions)."""

from collections.abc import Iterable, Sequence

from sqlalchemy import Row, func, select
from sqlalchemy.orm import Session, joinedload

from backend.data_access.models import (
    REFINEMENT_COMPLETED,
    TRANSCRIPTION_COMPLETED,
    TRANSCRIPTION_FAILED,
    TRANSCRIPTION_PENDING,
    VIDEO_READY,
    QuestionInterval,
    Video,
)


def nearest_by_embedding(db: Session, embedding: list[float], limit: int) -> Sequence[Row]:
    """Rows of (id, semantic_score), closest first by cosine distance. Only embedded questions of ready videos."""
    distance = QuestionInterval.embedding.cosine_distance(embedding)
    return db.execute(
        select(QuestionInterval.id, (1 - distance).label("semantic_score"))
        .join(Video, QuestionInterval.video_id == Video.id)
        .where(Video.status == VIDEO_READY, QuestionInterval.is_deleted.is_(False), QuestionInterval.embedding.is_not(None))
        .order_by(distance)
        .limit(limit)
    ).all()


def get_many_with_video(db: Session, interval_ids: list[int]) -> Iterable[QuestionInterval]:
    return db.scalars(
        select(QuestionInterval)
        .options(joinedload(QuestionInterval.video))
        .where(QuestionInterval.id.in_(interval_ids))
    )


def list_live_for_video(db: Session, video_id: int) -> list[QuestionInterval]:
    return list(
        db.scalars(
            select(QuestionInterval)
            .where(QuestionInterval.video_id == video_id, QuestionInterval.is_deleted.is_(False))
            .order_by(QuestionInterval.start_seconds)
        )
    )


def _embeddable():
    """Live records with their question and a refined answer: the only ones that get a vector."""
    return (
        QuestionInterval.is_deleted.is_(False),
        QuestionInterval.refinement_status == REFINEMENT_COMPLETED,
        QuestionInterval.question_original != "",
        QuestionInterval.answer_refined.is_not(None),
    )


def list_all_embeddable(db: Session) -> list[QuestionInterval]:
    return list(db.scalars(select(QuestionInterval).where(*_embeddable()).order_by(QuestionInterval.id)))


def count_missing_embeddings(db: Session) -> int:
    return db.scalar(select(func.count(QuestionInterval.id)).where(QuestionInterval.embedding.is_(None), *_embeddable())) or 0


def progress_for_video(db: Session, video_id: int) -> Row:
    """Counts over the live questions of one video: total, embedded, and transcripts completed / pending / failed."""
    status = QuestionInterval.transcription_status
    return db.execute(
        select(
            func.count(QuestionInterval.id).label("total"),
            func.count(QuestionInterval.embedding).label("embedded"),
            func.count(QuestionInterval.id).filter(status == TRANSCRIPTION_COMPLETED).label("transcribed"),
            func.count(QuestionInterval.id).filter(status == TRANSCRIPTION_PENDING).label("pending"),
            func.count(QuestionInterval.id).filter(status == TRANSCRIPTION_FAILED).label("failed"),
            func.count(QuestionInterval.id)
            .filter(QuestionInterval.refinement_status == REFINEMENT_COMPLETED)
            .label("refined"),
        ).where(QuestionInterval.video_id == video_id, QuestionInterval.is_deleted.is_(False))
    ).one()


def list_to_embed(db: Session, video_id: int, include_embedded: bool = False) -> list[QuestionInterval]:
    """Records of the video with a refined answer and (unless include_embedded) no vector yet."""
    query = select(QuestionInterval).where(QuestionInterval.video_id == video_id, *_embeddable())
    if not include_embedded:
        query = query.where(QuestionInterval.embedding.is_(None))
    return list(db.scalars(query.order_by(QuestionInterval.start_seconds)))


def list_to_transcribe(db: Session, video_id: int) -> list[QuestionInterval]:
    """Answers not transcribed yet: pending or failed."""
    return list(
        db.scalars(
            select(QuestionInterval)
            .where(
                QuestionInterval.video_id == video_id,
                QuestionInterval.is_deleted.is_(False),
                QuestionInterval.transcription_status != TRANSCRIPTION_COMPLETED,
            )
            .order_by(QuestionInterval.start_seconds)
        )
    )


def list_to_refine(db: Session, video_id: int) -> list[QuestionInterval]:
    """Live records of the video with a transcribed answer that are not refined yet (pending or failed)."""
    return list(
        db.scalars(
            select(QuestionInterval)
            .where(
                QuestionInterval.video_id == video_id,
                QuestionInterval.is_deleted.is_(False),
                QuestionInterval.transcription_status == TRANSCRIPTION_COMPLETED,
                QuestionInterval.refinement_status != REFINEMENT_COMPLETED,
            )
            .order_by(QuestionInterval.start_seconds)
        )
    )
