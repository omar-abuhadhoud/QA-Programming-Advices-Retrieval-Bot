from datetime import datetime
from dataclasses import dataclass
import logging
from time import perf_counter
from urllib.parse import parse_qs, urlparse

import httpx
from sqlalchemy.orm import Session

from backend.core.config import settings
from backend.data_access.models import QuestionInterval, Video
from backend.data_access.repositories import intervals as interval_repo
from backend.data_access.repositories import videos as video_repo
from backend.business.embeddings import get_embedding_service
from backend.business.text import normalize_text, parse_description_intervals
from backend.business.transcription import AudioClipper, Transcriber, transcribe_answers
from backend.data_access.models import TRANSCRIPTION_COMPLETED, TRANSCRIPTION_PENDING

YOUTUBE_API_URL = "https://www.googleapis.com/youtube/v3/videos"
logger = logging.getLogger(__name__)


@dataclass
class IngestedVideo:
    youtube_video_id: str
    url: str
    title: str
    intervals_imported: int
    intervals_updated: int = 0
    intervals_removed: int = 0
    intervals_unchanged: int = 0
    transcripts_completed: int = 0
    transcripts_failed: int = 0
    video_status: str | None = None
    fetch_elapsed_ms: float = 0.0
    parse_elapsed_ms: float = 0.0
    embed_elapsed_ms: float = 0.0
    embedding_provider: str | None = None
    embedding_model: str | None = None
    embedding_prompt_tokens: int | None = None
    embedding_total_tokens: int | None = None
    embedding_cost: float | None = None
    total_elapsed_ms: float = 0.0


class VideoAlreadyIngestedError(RuntimeError):
    pass


class VideoNotIngestedError(RuntimeError):
    pass


async def fetch_youtube_videos(video_ids: list[str]) -> list[dict]:
    if not settings.youtube_api_key:
        logger.error("event=youtube_fetch_failed reason=missing_api_key video_count=%s", len(video_ids))
        raise RuntimeError("YOUTUBE_API_KEY is required for ingestion")

    started_at = perf_counter()
    async with httpx.AsyncClient(timeout=30) as client:
        try:
            response = await client.get(
                YOUTUBE_API_URL,
                params={
                    "part": "snippet",
                    "id": ",".join(video_ids),
                    "key": settings.youtube_api_key,
                },
            )
            response.raise_for_status()
        except httpx.HTTPError:
            logger.exception(
                "event=youtube_fetch_failed video_count=%s video_ids=%s elapsed_ms=%.2f",
                len(video_ids),
                video_ids,
                _elapsed_ms(started_at),
            )
            raise

        items = response.json().get("items", [])
        logger.info(
            "event=youtube_fetch_finished video_count=%s returned_count=%s elapsed_ms=%.2f",
            len(video_ids),
            len(items),
            _elapsed_ms(started_at),
        )
        return items


async def fetch_youtube_video(video_id: str) -> dict:
    items = await fetch_youtube_videos([video_id])
    if not items:
        raise RuntimeError(f"YouTube video not found: {video_id}")
    return items[0]


async def ingest_video_url(
    db: Session,
    video_url: str,
    clipper: AudioClipper | None = None,
    transcriber: Transcriber | None = None,
) -> IngestedVideo:
    started_at = perf_counter()
    youtube_video_id = extract_youtube_video_id(video_url)
    canonical_url = canonical_youtube_video_url(youtube_video_id)
    if video_repo.exists(db, youtube_video_id):
        raise VideoAlreadyIngestedError(f"Video already ingested: {youtube_video_id}")

    fetch_started_at = perf_counter()
    item = await fetch_youtube_video(youtube_video_id)
    ingested = _ingest_video_item(db, item, canonical_url, clipper, transcriber)
    ingested.fetch_elapsed_ms = _elapsed_ms(fetch_started_at)
    ingested.total_elapsed_ms = _elapsed_ms(started_at)
    db.commit()
    _log_ingestion_summary("ingest", ingested)
    return ingested


async def update_video_url(
    db: Session,
    video_url: str,
    clipper: AudioClipper | None = None,
    transcriber: Transcriber | None = None,
) -> IngestedVideo:
    started_at = perf_counter()
    youtube_video_id = extract_youtube_video_id(video_url)
    canonical_url = canonical_youtube_video_url(youtube_video_id)
    video = video_repo.get_by_youtube_id(db, youtube_video_id)
    if video is None:
        raise VideoNotIngestedError(f"Video has not been ingested yet: {youtube_video_id}")

    fetch_started_at = perf_counter()
    item = await fetch_youtube_video(youtube_video_id)
    updated = _update_video_item(db, video, item, canonical_url, clipper, transcriber)
    updated.fetch_elapsed_ms = _elapsed_ms(fetch_started_at)
    updated.total_elapsed_ms = _elapsed_ms(started_at)
    db.commit()
    _log_ingestion_summary("update", updated)
    return updated


async def ingest_videos(
    db: Session,
    video_ids: list[str],
    clipper: AudioClipper | None = None,
    transcriber: Transcriber | None = None,
) -> list[IngestedVideo]:
    started_at = perf_counter()
    fetch_started_at = perf_counter()
    items = await fetch_youtube_videos(video_ids)
    fetch_elapsed_ms = _elapsed_ms(fetch_started_at)
    ingested: list[IngestedVideo] = []

    for item in items:
        youtube_video_id = item["id"]
        video = _ingest_video_item(db, item, canonical_youtube_video_url(youtube_video_id), clipper, transcriber)
        video.fetch_elapsed_ms = fetch_elapsed_ms
        ingested.append(video)

    db.commit()
    total_elapsed_ms = _elapsed_ms(started_at)
    for video in ingested:
        video.total_elapsed_ms = total_elapsed_ms
        _log_ingestion_summary("bulk_ingest", video)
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


def _ingest_video_item(
    db: Session,
    item: dict,
    canonical_url: str,
    clipper: AudioClipper | None = None,
    transcriber: Transcriber | None = None,
) -> IngestedVideo:
    started_at = perf_counter()
    youtube_video_id = item["id"]
    snippet = item.get("snippet", {})
    title = snippet.get("title") or youtube_video_id
    description = snippet.get("description") or ""
    published_at = _parse_datetime(snippet.get("publishedAt"))

    if video_repo.exists(db, youtube_video_id):
        raise VideoAlreadyIngestedError(f"Video already ingested: {youtube_video_id}")

    video = Video(youtube_video_id=youtube_video_id, title=title, url=canonical_url)
    db.add(video)

    video.title = title
    video.url = canonical_url
    video.description = description
    video.published_at = published_at
    db.flush()

    parse_started_at = perf_counter()
    intervals = [
        interval
        for interval in parse_description_intervals(description)
        if normalize_text(interval.question) not in {"مقدمة", "خاتمة"}
    ]
    parse_elapsed_ms = _elapsed_ms(parse_started_at)

    embed_started_at = perf_counter()
    embedding_service = get_embedding_service()
    embeddings = embedding_service.embed_questions([interval.question for interval in intervals])
    embedding_usage = embedding_service.last_usage
    embed_elapsed_ms = _elapsed_ms(embed_started_at)
    db_intervals = [
        QuestionInterval(
            video=video,
            start_seconds=interval.start_seconds,
            question_original=interval.question,
            end_seconds=interval.end_seconds,
            embedding=embedding,
        )
        for interval, embedding in zip(intervals, embeddings, strict=True)
    ]
    db.add_all(db_intervals)
    db.flush()  # interval ids identify each clip sent for transcription

    transcription = transcribe_answers(
        video,
        db_intervals,
        clipper,
        transcriber,
        language=settings.transcription_language,
        batch_size=settings.transcription_batch_size,
    )

    return IngestedVideo(
        youtube_video_id=youtube_video_id,
        url=canonical_url,
        title=title,
        intervals_imported=len(intervals),
        transcripts_completed=transcription.completed,
        transcripts_failed=transcription.failed,
        video_status=video.status,
        parse_elapsed_ms=parse_elapsed_ms,
        embed_elapsed_ms=embed_elapsed_ms,
        embedding_provider=embedding_usage.provider if embedding_usage else None,
        embedding_model=embedding_usage.model if embedding_usage else None,
        embedding_prompt_tokens=embedding_usage.prompt_tokens if embedding_usage else None,
        embedding_total_tokens=embedding_usage.total_tokens if embedding_usage else None,
        embedding_cost=embedding_usage.cost if embedding_usage else None,
        total_elapsed_ms=_elapsed_ms(started_at),
    )


def _update_video_item(
    db: Session,
    video: Video,
    item: dict,
    canonical_url: str,
    clipper: AudioClipper | None = None,
    transcriber: Transcriber | None = None,
) -> IngestedVideo:
    started_at = perf_counter()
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

    parse_started_at = perf_counter()
    parsed_intervals = [
        interval
        for interval in parse_description_intervals(description)
        if normalize_text(interval.question) not in {"مقدمة", "خاتمة"}
    ]
    parse_elapsed_ms = _elapsed_ms(parse_started_at)
    existing_by_start = {
        interval.start_seconds: interval
        for interval in interval_repo.list_for_video(db, video.id)
    }
    parsed_starts = {interval.start_seconds for interval in parsed_intervals}

    intervals_to_embed: list[tuple[QuestionInterval, str]] = []
    imported_count = 0
    unchanged_count = 0

    for parsed_interval in parsed_intervals:
        db_interval = existing_by_start.get(parsed_interval.start_seconds)
        if db_interval is None:
            db_interval = QuestionInterval(video=video, start_seconds=parsed_interval.start_seconds)
            db.add(db_interval)
            imported_count += 1
        elif (
            db_interval.question_original == parsed_interval.question
            and db_interval.end_seconds == parsed_interval.end_seconds
        ):
            unchanged_count += 1
            continue

        db_interval.question_original = parsed_interval.question
        db_interval.end_seconds = parsed_interval.end_seconds
        # The answer span may have moved, so its old transcript no longer applies.
        db_interval.answer_transcript = None
        db_interval.transcription_status = TRANSCRIPTION_PENDING
        db_interval.transcription_error = None
        intervals_to_embed.append((db_interval, parsed_interval.question))

    removed_intervals = [
        interval
        for start_seconds, interval in existing_by_start.items()
        if start_seconds not in parsed_starts
    ]
    for interval in removed_intervals:
        db.delete(interval)

    embed_started_at = perf_counter()
    embedding_service = get_embedding_service()
    embeddings = embedding_service.embed_questions([question for _, question in intervals_to_embed])
    embedding_usage = embedding_service.last_usage
    embed_elapsed_ms = _elapsed_ms(embed_started_at)
    for (db_interval, _), embedding in zip(intervals_to_embed, embeddings, strict=True):
        db_interval.embedding = embedding
    db.flush()

    # New and changed answers, plus any earlier ones that were never transcribed or failed.
    to_transcribe = [
        interval
        for start_seconds, interval in existing_by_start.items()
        if start_seconds in parsed_starts and interval.transcription_status != TRANSCRIPTION_COMPLETED
    ] + [db_interval for db_interval, _ in intervals_to_embed if db_interval.start_seconds not in existing_by_start]
    transcription = transcribe_answers(
        video,
        to_transcribe,
        clipper,
        transcriber,
        language=settings.transcription_language,
        batch_size=settings.transcription_batch_size,
    )

    return IngestedVideo(
        youtube_video_id=youtube_video_id,
        url=canonical_url,
        title=title,
        intervals_imported=imported_count,
        intervals_updated=len(intervals_to_embed) - imported_count,
        intervals_removed=len(removed_intervals),
        intervals_unchanged=unchanged_count,
        transcripts_completed=transcription.completed,
        transcripts_failed=transcription.failed,
        video_status=video.status,
        parse_elapsed_ms=parse_elapsed_ms,
        embed_elapsed_ms=embed_elapsed_ms,
        embedding_provider=embedding_usage.provider if embedding_usage else None,
        embedding_model=embedding_usage.model if embedding_usage else None,
        embedding_prompt_tokens=embedding_usage.prompt_tokens if embedding_usage else None,
        embedding_total_tokens=embedding_usage.total_tokens if embedding_usage else None,
        embedding_cost=embedding_usage.cost if embedding_usage else None,
        total_elapsed_ms=_elapsed_ms(started_at),
    )


def _parse_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _log_ingestion_summary(operation: str, ingested: IngestedVideo) -> None:
    logger.info(
        "event=ingestion_finished operation=%s youtube_video_id=%s title=%r video_status=%s intervals_imported=%s intervals_updated=%s intervals_removed=%s intervals_unchanged=%s transcripts_completed=%s transcripts_failed=%s embedding_provider=%s embedding_model=%s embedding_prompt_tokens=%s embedding_total_tokens=%s embedding_cost=%s fetch_elapsed_ms=%.2f parse_elapsed_ms=%.2f embed_elapsed_ms=%.2f total_elapsed_ms=%.2f",
        operation,
        ingested.youtube_video_id,
        ingested.title,
        ingested.video_status,
        ingested.intervals_imported,
        ingested.intervals_updated,
        ingested.intervals_removed,
        ingested.intervals_unchanged,
        ingested.transcripts_completed,
        ingested.transcripts_failed,
        ingested.embedding_provider,
        ingested.embedding_model,
        ingested.embedding_prompt_tokens,
        ingested.embedding_total_tokens,
        ingested.embedding_cost,
        ingested.fetch_elapsed_ms,
        ingested.parse_elapsed_ms,
        ingested.embed_elapsed_ms,
        ingested.total_elapsed_ms,
    )


def _elapsed_ms(started_at: float) -> float:
    return (perf_counter() - started_at) * 1000
