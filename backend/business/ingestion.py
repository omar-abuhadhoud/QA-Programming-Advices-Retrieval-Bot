"""Ingestion: keeping a video's saved questions in sync with its description.

Ingesting is the same call for a new video and for one already saved. It
compares the questions in the description with the live saved ones:

* a question with the same start, end and text is kept as it is;
* a question that is new or changed in any way is added as a new row
  (no vector, answer 'pending');
* a saved question that no longer appears is soft-deleted, so the retrievals
  that point to it are kept. Saved questions are never edited.

Embedding the questions and transcribing the answers are separate steps run as
background jobs (see `backend/workers/`); the video stays 'processing' until
both have finished for every live question.
"""

from collections import defaultdict
from collections.abc import Sequence
from datetime import datetime, timezone
from dataclasses import dataclass, field
import logging
from time import perf_counter
from urllib.parse import parse_qs, urlparse

import httpx
from sqlalchemy.orm import Session

from backend.business.text import ParsedInterval, normalize_text, parse_description_intervals
from backend.business.videos import refresh_video_status
from backend.core.config import settings
from backend.data_access.models import QuestionInterval, Video
from backend.data_access.repositories import intervals as interval_repo
from backend.data_access.repositories import videos as video_repo

YOUTUBE_API_URL = "https://www.googleapis.com/youtube/v3/videos"
logger = logging.getLogger(__name__)
SKIPPED_QUESTIONS = {"مقدمة", "خاتمة", "بداية البث"}


@dataclass
class IngestedVideo:
    youtube_video_id: str
    url: str
    title: str
    created: bool = False
    intervals_added: int = 0
    intervals_removed: int = 0
    intervals_unchanged: int = 0
    video_status: str | None = None
    fetch_elapsed_ms: float = 0.0
    parse_elapsed_ms: float = 0.0
    total_elapsed_ms: float = 0.0


@dataclass
class SyncPlan:
    keep: list[QuestionInterval] = field(default_factory=list)
    add: list[ParsedInterval] = field(default_factory=list)
    remove: list[QuestionInterval] = field(default_factory=list)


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


async def ingest_video_url(db: Session, video_url: str) -> IngestedVideo:
    """Save a new video's questions, or bring a saved video's questions in line with its description."""
    started_at = perf_counter()
    youtube_video_id = extract_youtube_video_id(video_url)
    fetch_started_at = perf_counter()
    item = await fetch_youtube_video(youtube_video_id)
    fetch_elapsed_ms = _elapsed_ms(fetch_started_at)
    ingested = _sync_video_item(db, item)
    ingested.fetch_elapsed_ms = fetch_elapsed_ms
    ingested.total_elapsed_ms = _elapsed_ms(started_at)
    db.commit()
    _log_ingestion_summary(ingested)
    return ingested


async def ingest_videos(db: Session, video_ids: list[str]) -> list[IngestedVideo]:
    started_at = perf_counter()
    fetch_started_at = perf_counter()
    items = await fetch_youtube_videos(video_ids)
    fetch_elapsed_ms = _elapsed_ms(fetch_started_at)
    ingested = [_sync_video_item(db, item) for item in items]
    db.commit()
    total_elapsed_ms = _elapsed_ms(started_at)
    for video in ingested:
        video.fetch_elapsed_ms = fetch_elapsed_ms
        video.total_elapsed_ms = total_elapsed_ms
        _log_ingestion_summary(video)
    return ingested


def plan_sync(live: Sequence[QuestionInterval], parsed: Sequence[ParsedInterval]) -> SyncPlan:
    """Match each question in the description to a live saved one with the same start, end and text."""
    unmatched: dict[tuple, list[QuestionInterval]] = defaultdict(list)
    for interval in live:
        unmatched[(interval.start_seconds, interval.end_seconds, interval.question_original)].append(interval)

    plan = SyncPlan()
    for question in parsed:
        candidates = unmatched.get((question.start_seconds, question.end_seconds, question.question))
        if candidates:
            plan.keep.append(candidates.pop())
        else:
            plan.add.append(question)
    plan.remove = [interval for intervals in unmatched.values() for interval in intervals]
    return plan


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


def _sync_video_item(db: Session, item: dict) -> IngestedVideo:
    youtube_video_id = item["id"]
    canonical_url = canonical_youtube_video_url(youtube_video_id)
    snippet = item.get("snippet", {})
    title = snippet.get("title") or youtube_video_id

    video = video_repo.get_by_youtube_id(db, youtube_video_id)
    created = video is None
    if created:
        video = Video(youtube_video_id=youtube_video_id, title=title, url=canonical_url)
        db.add(video)
    video.title = title
    video.url = canonical_url
    video.description = snippet.get("description") or ""
    video.published_at = _parse_datetime(snippet.get("publishedAt"))
    db.flush()

    parse_started_at = perf_counter()
    parsed = _parse_questions(video.description)
    parse_elapsed_ms = _elapsed_ms(parse_started_at)
    live = [] if created else interval_repo.list_live_for_video(db, video.id)
    plan = plan_sync(live, parsed)

    deleted_at = datetime.now(timezone.utc)
    for interval in plan.remove:
        interval.is_deleted = True
        interval.deleted_at = deleted_at
    db.flush()  # free their start times before the new rows take them
    db.add_all(
        QuestionInterval(
            video=video,
            start_seconds=question.start_seconds,
            end_seconds=question.end_seconds,
            question_original=question.question,
        )
        for question in plan.add
    )
    refresh_video_status(db, video)

    return IngestedVideo(
        youtube_video_id=youtube_video_id,
        url=canonical_url,
        title=title,
        created=created,
        intervals_added=len(plan.add),
        intervals_removed=len(plan.remove),
        intervals_unchanged=len(plan.keep),
        video_status=video.status,
        parse_elapsed_ms=parse_elapsed_ms,
    )


def _parse_questions(description: str) -> list[ParsedInterval]:
    return [
        interval
        for interval in parse_description_intervals(description)
        if normalize_text(interval.question) not in SKIPPED_QUESTIONS
    ]


def _parse_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    return datetime.fromisoformat(value.replace("Z", "+00:00"))


def _log_ingestion_summary(ingested: IngestedVideo) -> None:
    logger.info(
        "event=ingestion_finished youtube_video_id=%s title=%r created=%s video_status=%s "
        "intervals_added=%s intervals_removed=%s intervals_unchanged=%s "
        "fetch_elapsed_ms=%.2f parse_elapsed_ms=%.2f total_elapsed_ms=%.2f",
        ingested.youtube_video_id,
        ingested.title,
        ingested.created,
        ingested.video_status,
        ingested.intervals_added,
        ingested.intervals_removed,
        ingested.intervals_unchanged,
        ingested.fetch_elapsed_ms,
        ingested.parse_elapsed_ms,
        ingested.total_elapsed_ms,
    )


def _elapsed_ms(started_at: float) -> float:
    return (perf_counter() - started_at) * 1000
