"""Admin endpoints: ingesting videos, then embedding and transcribing them in the background.

1. POST /admin/ingestion/videos           syncs a video's questions with its description (quick).
2. POST /admin/videos/transcription       queues transcription of its answers.
3. POST /admin/videos/refinement          queues the language model's cleaning of each transcribed answer.
4. POST /admin/videos/embeddings          queues embedding of each question with its refined answer.
5. GET  /admin/videos/{youtube_video_id}  shows its progress and the state of its jobs.

Steps 2 to 4 return 202 at once; a video becomes 'ready' (searchable) when
every record is transcribed, refined and embedded.
"""

import logging

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from backend.api.dependencies import current_user, get_db, request_id
from backend.api.schemas import (
    AdminVideoResponse,
    EmbedQuestionsRequest,
    IngestedVideoResponse,
    IngestVideoRequest,
    IngestVideoResponse,
    JobStartedResponse,
    JobStateResponse,
    VideoProgressResponse,
)
from backend.business.ingestion import IngestedVideo, extract_youtube_video_id, ingest_video_url
from backend.business.videos import video_progress
from backend.data_access.models import Video
from backend.data_access.repositories import videos as video_repo
from backend.integrations.llm import get_language_model
from backend.integrations.transcription import get_transcriber
from backend.workers import embeddings as embedding_worker
from backend.workers import refinement as refinement_worker
from backend.workers import transcription as transcription_worker
from backend.workers.runner import JobState

router = APIRouter(tags=["admin"], dependencies=[Depends(current_user)])
api_logger = logging.getLogger("backend.api.access")


@router.get("/admin/ingestion/videos", response_model=list[AdminVideoResponse])
def list_admin_ingested_videos(db: Session = Depends(get_db)) -> list[AdminVideoResponse]:
    videos = video_repo.list_newest_first(db)
    return [
        AdminVideoResponse(
            id=video.id,
            youtube_video_id=video.youtube_video_id,
            url=video.url,
            title=video.title,
            status=video.status,
            ingested_at=video.created_at,
        )
        for video in videos
    ]


@router.post("/admin/ingestion/videos", response_model=IngestVideoResponse)
async def admin_ingest_video(
    payload: IngestVideoRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> IngestVideoResponse:
    """Save a new video, or sync a saved one: add new or changed questions, soft-delete those gone."""
    req_id = request_id(request)
    try:
        ingested = await ingest_video_url(db, payload.video_url)
    except RuntimeError as exc:
        api_logger.exception("event=ingestion_failed request_id=%s video_url=%r", req_id, payload.video_url)
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    return _ingestion_response(ingested)


@router.post("/admin/videos/embeddings", response_model=JobStartedResponse, status_code=status.HTTP_202_ACCEPTED)
def admin_embed_video_questions(payload: EmbedQuestionsRequest, db: Session = Depends(get_db)) -> JobStartedResponse:
    """Queue embedding of the video's questions that have no vector (all of them with include_embedded)."""
    video = _get_video(db, payload.video_url)
    if not embedding_worker.start_question_embedding(video.youtube_video_id, include_embedded=payload.include_embedded):
        raise HTTPException(status_code=409, detail="Embedding is already queued or running for this video")
    return JobStartedResponse(youtube_video_id=video.youtube_video_id, job="embeddings", status="queued")


@router.post("/admin/videos/transcription", response_model=JobStartedResponse, status_code=status.HTTP_202_ACCEPTED)
def admin_transcribe_video_answers(payload: IngestVideoRequest, db: Session = Depends(get_db)) -> JobStartedResponse:
    """Queue transcription of the video's answers that are pending or failed."""
    transcriber = get_transcriber()
    if transcriber is None:
        raise HTTPException(status_code=409, detail="No transcription provider is configured (TRANSCRIPTION_PROVIDER)")
    video = _get_video(db, payload.video_url)
    if not transcription_worker.start_answer_transcription(video.youtube_video_id, transcriber):
        raise HTTPException(status_code=409, detail="Transcription is already queued or running for this video")
    return JobStartedResponse(youtube_video_id=video.youtube_video_id, job="transcription", status="queued")


@router.post("/admin/videos/refinement", response_model=JobStartedResponse, status_code=status.HTTP_202_ACCEPTED)
def admin_refine_video_records(payload: IngestVideoRequest, db: Session = Depends(get_db)) -> JobStartedResponse:
    """Queue refinement of the video's transcribed records that are not refined yet."""
    model = get_language_model()
    if model is None:
        raise HTTPException(status_code=409, detail="No language model is configured (LLM_PROVIDER)")
    video = _get_video(db, payload.video_url)
    if not refinement_worker.start_refinement(video.youtube_video_id, model):
        raise HTTPException(status_code=409, detail="Refinement is already queued or running for this video")
    return JobStartedResponse(youtube_video_id=video.youtube_video_id, job="refinement", status="queued")


@router.get("/admin/videos/{youtube_video_id}", response_model=VideoProgressResponse)
def admin_video_progress(youtube_video_id: str, db: Session = Depends(get_db)) -> VideoProgressResponse:
    video = video_repo.get_by_youtube_id(db, youtube_video_id)
    if video is None:
        raise HTTPException(status_code=404, detail=f"Video has not been ingested yet: {youtube_video_id}")
    progress = video_progress(db, video)
    return VideoProgressResponse(
        youtube_video_id=video.youtube_video_id,
        title=video.title,
        status=video.status,
        questions=progress.questions,
        embedded=progress.embedded,
        transcribed=progress.transcribed,
        transcription_pending=progress.transcription_pending,
        transcription_failed=progress.transcription_failed,
        refined=progress.refined,
        embedding_job=_job_response(embedding_worker.job_state(youtube_video_id)),
        transcription_job=_job_response(transcription_worker.job_state(youtube_video_id)),
        refinement_job=_job_response(refinement_worker.job_state(youtube_video_id)),
    )


def _get_video(db: Session, video_url: str) -> Video:
    try:
        youtube_video_id = extract_youtube_video_id(video_url)
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    video = video_repo.get_by_youtube_id(db, youtube_video_id)
    if video is None:
        raise HTTPException(status_code=404, detail=f"Video has not been ingested yet: {youtube_video_id}")
    return video


def _job_response(state: JobState | None) -> JobStateResponse | None:
    if state is None:
        return None
    return JobStateResponse(
        status=state.status,
        queued_at=state.queued_at,
        started_at=state.started_at,
        finished_at=state.finished_at,
        error=state.error,
        total=state.total,
        done=state.done,
        percent=state.percent,
    )


def _ingestion_response(video: IngestedVideo) -> IngestVideoResponse:
    return IngestVideoResponse(
        video=IngestedVideoResponse(
            youtube_video_id=video.youtube_video_id,
            url=video.url,
            title=video.title,
            created=video.created,
            intervals_added=video.intervals_added,
            intervals_removed=video.intervals_removed,
            intervals_unchanged=video.intervals_unchanged,
            video_status=video.video_status,
        )
    )
