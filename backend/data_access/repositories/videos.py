"""Queries on videos."""

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.data_access.models import Video


def exists(db: Session, youtube_video_id: str) -> bool:
    return db.scalar(select(Video.id).where(Video.youtube_video_id == youtube_video_id)) is not None


def get_by_youtube_id(db: Session, youtube_video_id: str) -> Video | None:
    return db.scalar(select(Video).where(Video.youtube_video_id == youtube_video_id))


def list_newest_first(db: Session) -> list[Video]:
    return list(db.scalars(select(Video).order_by(Video.created_at.desc(), Video.id.desc())))
