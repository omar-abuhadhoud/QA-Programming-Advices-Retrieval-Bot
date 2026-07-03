from datetime import datetime
from dataclasses import dataclass
from urllib.parse import parse_qs, urlparse

import httpx
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import QuestionInterval, Video
from app.services.embeddings import get_embedding_service
from app.services.text import normalize_text, parse_description_intervals

YOUTUBE_API_URL = "https://www.googleapis.com/youtube/v3/videos"


@dataclass
class IngestedVideo:
    youtube_video_id: str
    url: str
    title: str
    intervals_imported: int
    intervals_updated: int = 0
    intervals_removed: int = 0
    intervals_unchanged: int = 0


class VideoAlreadyIngestedError(RuntimeError):
    pass


class VideoNotIngestedError(RuntimeError):
    pass


async def fetch_youtube_videos(video_ids: list[str]) -> list[dict]:
    if not settings.youtube_api_key:
        raise RuntimeError("YOUTUBE_API_KEY is required for ingestion")

    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.get(
            YOUTUBE_API_URL,
            params={
                "part": "snippet",
                "id": ",".join(video_ids),
                "key": settings.youtube_api_key,
            },
        )
        response.raise_for_status()
        return response.json().get("items", [])


async def fetch_youtube_video(video_id: str) -> dict:
    items = await fetch_youtube_videos([video_id])
    if not items:
        raise RuntimeError(f"YouTube video not found: {video_id}")
    return items[0]


async def ingest_video_url(db: Session, video_url: str) -> IngestedVideo:
    youtube_video_id = extract_youtube_video_id(video_url)
    canonical_url = canonical_youtube_video_url(youtube_video_id)
    if db.scalar(select(Video.id).where(Video.youtube_video_id == youtube_video_id)) is not None:
        raise VideoAlreadyIngestedError(f"Video already ingested: {youtube_video_id}")

    item = await fetch_youtube_video(youtube_video_id)
    ingested = _ingest_video_item(db, item, canonical_url)
    db.commit()
    return ingested


async def update_video_url(db: Session, video_url: str) -> IngestedVideo:
    youtube_video_id = extract_youtube_video_id(video_url)
    canonical_url = canonical_youtube_video_url(youtube_video_id)
    video = db.scalar(select(Video).where(Video.youtube_video_id == youtube_video_id))
    if video is None:
        raise VideoNotIngestedError(f"Video has not been ingested yet: {youtube_video_id}")

    item = await fetch_youtube_video(youtube_video_id)
    updated = _update_video_item(db, video, item, canonical_url)
    db.commit()
    return updated


async def ingest_videos(db: Session, video_ids: list[str]) -> list[IngestedVideo]:
    items = await fetch_youtube_videos(video_ids)
    ingested: list[IngestedVideo] = []

    for item in items:
        youtube_video_id = item["id"]
        ingested.append(_ingest_video_item(db, item, canonical_youtube_video_url(youtube_video_id)))

    db.commit()
    return ingested


def extract_youtube_video_id(video_url: str) -> str:
    parsed = urlparse(video_url)
    host = parsed.netloc.lower()

    if host.endswith("youtu.be"):
        video_id = parsed.path.strip("/").split("/", 1)[0]
    elif "youtube.com" in host:
        if parsed.path == "/watch":
            video_id = parse_qs(parsed.query).get("v", [""])[0]
        elif parsed.path.startswith(("/live/", "/shorts/", "/embed/")):
            video_id = parsed.path.strip("/").split("/")[1]
        else:
            video_id = ""
    else:
        video_id = video_url.strip()

    if not video_id:
        raise RuntimeError(f"Could not extract YouTube video ID from URL: {video_url}")
    return video_id


def canonical_youtube_video_url(youtube_video_id: str) -> str:
    return f"https://www.youtube.com/watch?v={youtube_video_id}"


def _ingest_video_item(db: Session, item: dict, canonical_url: str) -> IngestedVideo:
    youtube_video_id = item["id"]
    snippet = item.get("snippet", {})
    title = snippet.get("title") or youtube_video_id
    description = snippet.get("description") or ""
    published_at = _parse_datetime(snippet.get("publishedAt"))

    video = db.scalar(select(Video).where(Video.youtube_video_id == youtube_video_id))
    if video is not None:
        raise VideoAlreadyIngestedError(f"Video already ingested: {youtube_video_id}")

    video = Video(youtube_video_id=youtube_video_id, title=title, url=canonical_url)
    db.add(video)

    video.title = title
    video.url = canonical_url
    video.description = description
    video.published_at = published_at
    db.flush()

    intervals = [
        interval
        for interval in parse_description_intervals(description)
        if normalize_text(interval.question) not in {"مقدمة", "خاتمة"}
    ]
    normalized_questions = [normalize_text(interval.question) for interval in intervals]
    embeddings = get_embedding_service().embed_passages(normalized_questions)
    db.add_all(
        [
            QuestionInterval(
                video=video,
                start_seconds=interval.start_seconds,
                question_original=interval.question,
                question_normalized=normalized,
                end_seconds=interval.end_seconds,
                embedding=embedding,
            )
            for interval, normalized, embedding in zip(intervals, normalized_questions, embeddings, strict=True)
        ]
    )

    return IngestedVideo(
        youtube_video_id=youtube_video_id,
        url=canonical_url,
        title=title,
        intervals_imported=len(intervals),
    )


def _update_video_item(db: Session, video: Video, item: dict, canonical_url: str) -> IngestedVideo:
    youtube_video_id = item["id"]
    snippet = item.get("snippet", {})
    title = snippet.get("title") or youtube_video_id
    description = snippet.get("description") or ""
    published_at = _parse_datetime(snippet.get("publishedAt"))

    video.title = title
    video.url = canonical_url
    video.description = description
    video.published_at = published_at
    db.flush()

    parsed_intervals = [
        interval
        for interval in parse_description_intervals(description)
        if normalize_text(interval.question) not in {"مقدمة", "خاتمة"}
    ]
    existing_by_start = {
        interval.start_seconds: interval
        for interval in db.scalars(select(QuestionInterval).where(QuestionInterval.video_id == video.id))
    }
    parsed_starts = {interval.start_seconds for interval in parsed_intervals}

    intervals_to_embed: list[tuple[QuestionInterval, str]] = []
    imported_count = 0
    unchanged_count = 0

    for parsed_interval in parsed_intervals:
        normalized = normalize_text(parsed_interval.question)
        db_interval = existing_by_start.get(parsed_interval.start_seconds)
        if db_interval is None:
            db_interval = QuestionInterval(video=video, start_seconds=parsed_interval.start_seconds)
            db.add(db_interval)
            imported_count += 1
        elif (
            db_interval.question_original == parsed_interval.question
            and db_interval.question_normalized == normalized
            and db_interval.end_seconds == parsed_interval.end_seconds
        ):
            unchanged_count += 1
            continue

        db_interval.question_original = parsed_interval.question
        db_interval.question_normalized = normalized
        db_interval.end_seconds = parsed_interval.end_seconds
        intervals_to_embed.append((db_interval, normalized))

    removed_intervals = [
        interval
        for start_seconds, interval in existing_by_start.items()
        if start_seconds not in parsed_starts
    ]
    for interval in removed_intervals:
        db.delete(interval)

    embeddings = get_embedding_service().embed_passages([normalized for _, normalized in intervals_to_embed])
    for (db_interval, _), embedding in zip(intervals_to_embed, embeddings, strict=True):
        db_interval.embedding = embedding

    return IngestedVideo(
        youtube_video_id=youtube_video_id,
        url=canonical_url,
        title=title,
        intervals_imported=imported_count,
        intervals_updated=len(intervals_to_embed) - imported_count,
        intervals_removed=len(removed_intervals),
        intervals_unchanged=unchanged_count,
    )


def _parse_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00"))
