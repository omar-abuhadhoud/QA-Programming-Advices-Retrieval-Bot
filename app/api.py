from datetime import datetime, timezone
from hmac import compare_digest
import logging

from fastapi import Depends, FastAPI, Header, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.db.models import UserQuestion, Video
from app.db.session import get_db
from app.schemas import (
    AdminVideoResponse,
    AskQuestionRequest,
    AskQuestionResponse,
    FeedbackRequest,
    HealthResponse,
    IngestVideoRequest,
    IngestVideoResponse,
    IngestedVideoResponse,
    QuestionFeedbackResponse,
    RetrievalResultResponse,
)
from app.services.feedback import save_question_feedback
from app.services.ingestion import VideoAlreadyIngestedError, VideoNotIngestedError, ingest_video_url, update_video_url
from app.services.llm_classifier import RELATED_LABEL, get_llm_classifier
from app.services.query_guard import (
    UNRELATED_RESPONSE,
    check_query_before_retrieval,
    low_confidence_message,
)
from app.services.rate_limit import RateLimitExceededError, check_ask_rate_limit
from app.services.retrieval import has_indexed_question_keyword_match, retrieve_intervals, save_retrieval_results
from app.services.text import seconds_to_timestamp
from app.services.users import get_or_create_user

logging.basicConfig(
    level=getattr(logging, settings.log_level.upper(), logging.INFO),
    format="%(asctime)s %(levelname)s %(name)s - %(message)s",
)

app = FastAPI(title="YouTube Live QA Bot API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(status="ok", time=datetime.now(timezone.utc))


def require_api_key(x_api_key: str = Header(default="")) -> None:
    if not settings.api_key:
        raise HTTPException(status_code=500, detail="API_KEY is not configured")

    if not x_api_key or not compare_digest(x_api_key, settings.api_key):
        raise HTTPException(status_code=401, detail="Invalid API key")


@app.post("/questions/ask", response_model=AskQuestionResponse, dependencies=[Depends(require_api_key)])
def ask_question(payload: AskQuestionRequest, db: Session = Depends(get_db)) -> AskQuestionResponse:
    try:
        check_ask_rate_limit(db, payload.user)
    except RateLimitExceededError as exc:
        raise HTTPException(
            status_code=429,
            detail=str(exc),
            headers={"Retry-After": str(exc.retry_after_seconds)},
        ) from exc

    user = get_or_create_user(db, payload.user)
    guard = check_query_before_retrieval(payload.question)
    if not guard.should_retrieve:
        db.commit()
        return AskQuestionResponse(results=[], message=guard.message)

    if not has_indexed_question_keyword_match(db, payload.question):
        try:
            classifier_label = get_llm_classifier().classify(payload.question)
        except RuntimeError:
            db.commit()
            return AskQuestionResponse(results=[], message=UNRELATED_RESPONSE)
        if classifier_label != RELATED_LABEL:
            db.commit()
            return AskQuestionResponse(results=[], message=UNRELATED_RESPONSE)

    user_question, ranked = retrieve_intervals(db, payload.question, payload.limit)
    user_question.user = user
    db.add(user_question)

    message = low_confidence_message(ranked)
    if message is not None:
        db.commit()
        return AskQuestionResponse(user_question_id=user_question.id, results=[], message=message)

    results = save_retrieval_results(db, user_question, ranked)
    db.commit()

    return AskQuestionResponse(
        user_question_id=user_question.id,
        results=[
            RetrievalResultResponse(
                result_id=result.id,
                interval_id=result.interval.id,
                rank=result.rank,
                question=result.interval.question_original,
                video_title=result.interval.video.title,
                youtube_video_id=result.interval.video.youtube_video_id,
                start_seconds=result.interval.start_seconds,
                end_seconds=result.interval.end_seconds,
                url=_timestamp_url(result.interval.video.youtube_video_id, result.interval.start_seconds),
                semantic_score=result.semantic_score,
                keyword_score=result.keyword_score,
                final_score=result.final_score,
            )
            for result in results
        ],
    )


@app.post(
    "/questions/{user_question_id}/feedback",
    response_model=QuestionFeedbackResponse,
    dependencies=[Depends(require_api_key)],
)
def submit_question_feedback(
    user_question_id: int, payload: FeedbackRequest, db: Session = Depends(get_db)
) -> QuestionFeedbackResponse:
    try:
        feedback = save_question_feedback(db, user_question_id, payload.user, payload.score)
    except LookupError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc

    return QuestionFeedbackResponse(
        feedback_id=feedback.id,
        user_question_id=feedback.user_question_id,
        score=feedback.score,
    )


@app.get("/admin/ingestion/videos", response_model=list[AdminVideoResponse])
def list_admin_ingested_videos(db: Session = Depends(get_db)) -> list[AdminVideoResponse]:
    videos = db.scalars(select(Video).order_by(Video.created_at.desc(), Video.id.desc())).all()
    return [
        AdminVideoResponse(
            id=video.id,
            youtube_video_id=video.youtube_video_id,
            url=video.url,
            title=video.title,
            ingested_at=video.created_at,
        )
        for video in videos
    ]


@app.post("/admin/ingestion/videos", response_model=IngestVideoResponse)
async def admin_ingest_video_descriptions(
    payload: IngestVideoRequest, db: Session = Depends(get_db)
) -> IngestVideoResponse:
    try:
        ingested = await ingest_video_url(db, payload.video_url)
    except VideoAlreadyIngestedError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return IngestVideoResponse(
        video=IngestedVideoResponse(
            youtube_video_id=ingested.youtube_video_id,
            url=ingested.url,
            title=ingested.title,
            intervals_imported=ingested.intervals_imported,
            intervals_updated=ingested.intervals_updated,
            intervals_removed=ingested.intervals_removed,
            intervals_unchanged=ingested.intervals_unchanged,
        )
    )


@app.put("/admin/ingestion/videos", response_model=IngestVideoResponse)
async def admin_update_video_descriptions(
    payload: IngestVideoRequest, db: Session = Depends(get_db)
) -> IngestVideoResponse:
    try:
        updated = await update_video_url(db, payload.video_url)
    except VideoNotIngestedError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    return IngestVideoResponse(
        video=IngestedVideoResponse(
            youtube_video_id=updated.youtube_video_id,
            url=updated.url,
            title=updated.title,
            intervals_imported=updated.intervals_imported,
            intervals_updated=updated.intervals_updated,
            intervals_removed=updated.intervals_removed,
            intervals_unchanged=updated.intervals_unchanged,
        )
    )


def _timestamp_url(youtube_video_id: str, start_seconds: int) -> str:
    return f"https://youtu.be/{youtube_video_id}?t={start_seconds}"
