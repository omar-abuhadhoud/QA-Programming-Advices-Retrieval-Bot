from datetime import datetime, timezone
from hmac import compare_digest
import logging
import time
from uuid import uuid4

from fastapi import Depends, FastAPI, Header, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.logging import configure_logging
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
from app.services.query_guard import low_confidence_message
from app.services import retrieval
from app.services.retrieval import retrieve_intervals, save_retrieval_results
from app.services.text import seconds_to_timestamp
from app.services.users import get_or_create_user

PROVIDER_UNAVAILABLE_RESPONSE = "الخدمة بطيئة حاليا بسبب مزود الذكاء الاصطناعي. حاول مرة أخرى بعد قليل."

configure_logging()
logger = logging.getLogger(__name__)
api_logger = logging.getLogger("app.api.access")

app = FastAPI(title="YouTube Live QA Bot API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def log_api_request(request: Request, call_next):
    request_id = uuid4().hex[:12]
    request.state.request_id = request_id
    started_at = time.perf_counter()
    client_host = request.client.host if request.client else "-"

    api_logger.info(
        "event=request_started request_id=%s method=%s path=%s client=%s",
        request_id,
        request.method,
        request.url.path,
        client_host,
    )

    try:
        response = await call_next(request)
    except Exception:
        duration_ms = (time.perf_counter() - started_at) * 1000
        api_logger.exception(
            "event=request_failed request_id=%s method=%s path=%s client=%s duration_ms=%.2f",
            request_id,
            request.method,
            request.url.path,
            client_host,
            duration_ms,
        )
        raise

    duration_ms = (time.perf_counter() - started_at) * 1000
    api_logger.info(
        "event=request_finished request_id=%s method=%s path=%s status_code=%s client=%s duration_ms=%.2f",
        request_id,
        request.method,
        request.url.path,
        response.status_code,
        client_host,
        duration_ms,
    )
    response.headers["X-Request-ID"] = request_id
    return response


@app.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    return HealthResponse(status="ok", time=datetime.now(timezone.utc))


def require_api_key(request: Request, x_api_key: str = Header(default="")) -> None:
    if not settings.api_key:
        api_logger.error(
            "event=api_key_not_configured request_id=%s path=%s",
            getattr(request.state, "request_id", "-"),
            request.url.path,
        )
        raise HTTPException(status_code=500, detail="API_KEY is not configured")

    if not x_api_key or not compare_digest(x_api_key, settings.api_key):
        client_host = request.client.host if request.client else "-"
        api_logger.warning(
            "event=api_key_invalid request_id=%s path=%s client=%s",
            getattr(request.state, "request_id", "-"),
            request.url.path,
            client_host,
        )
        raise HTTPException(status_code=401, detail="Invalid API key")


@app.post("/questions/ask", response_model=AskQuestionResponse, dependencies=[Depends(require_api_key)])
def ask_question(
    payload: AskQuestionRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> AskQuestionResponse:
    started_at = time.perf_counter()
    request_id = getattr(request.state, "request_id", "-")
    api_logger.info(
        "event=question_received request_id=%s user_source=%s external_user_id=%s limit=%s question=%r",
        request_id,
        payload.user.source,
        payload.user.external_user_id,
        payload.limit,
        payload.question,
    )
    user = get_or_create_user(db, payload.user)
    try:
        user_question, ranked = retrieve_intervals(db, payload.question, payload.limit)
    except RuntimeError:
        logger.exception(
            "event=question_failed request_id=%s user_source=%s external_user_id=%s question=%r elapsed_ms=%.2f",
            request_id,
            payload.user.source,
            payload.user.external_user_id,
            payload.question,
            _elapsed_ms(started_at),
        )
        db.commit()
        return AskQuestionResponse(results=[], message=PROVIDER_UNAVAILABLE_RESPONSE)

    user_question.user = user
    db.add(user_question)

    message = low_confidence_message(ranked)
    retrieval_decision = retrieval.last_retrieval_decision.get()
    if message is not None:
        db.commit()
        api_logger.info(
            "event=question_rejected_by_reranker request_id=%s user_question_id=%s user_source=%s external_user_id=%s outcome=reranker_below_threshold reranker_accepted_count=%s reranker_acceptance_threshold=%s reranker_highest_calculated_score=%s reranker_highest_score_question=%r reranker_highest_score_passed_threshold=%s highest_semantic_score=%s highest_keyword_score=%s top_accepted_rerank_score=%s question=%r elapsed_ms=%.2f",
            request_id,
            user_question.id,
            payload.user.source,
            payload.user.external_user_id,
            len(ranked),
            retrieval_decision.reranker_threshold if retrieval_decision else None,
            retrieval_decision.highest_calculated_rerank_score if retrieval_decision else None,
            retrieval_decision.highest_rerank_question if retrieval_decision else None,
            retrieval_decision.highest_score_passed_threshold if retrieval_decision else None,
            retrieval_decision.highest_semantic_score if retrieval_decision else None,
            retrieval_decision.highest_keyword_score if retrieval_decision else None,
            _top_score(ranked, "final_score"),
            payload.question,
            _elapsed_ms(started_at),
        )
        return AskQuestionResponse(user_question_id=user_question.id, results=[], message=message)

    results = save_retrieval_results(db, user_question, ranked)
    db.commit()
    api_logger.info(
        "event=question_answered_by_reranker request_id=%s user_question_id=%s user_source=%s external_user_id=%s outcome=reranker_accepted reranker_accepted_count=%s reranker_acceptance_threshold=%s reranker_highest_calculated_score=%s reranker_highest_score_question=%r reranker_highest_score_passed_threshold=%s highest_semantic_score=%s highest_keyword_score=%s top_accepted_rerank_score=%s question=%r elapsed_ms=%.2f",
        request_id,
        user_question.id,
        payload.user.source,
        payload.user.external_user_id,
        len(results),
        retrieval_decision.reranker_threshold if retrieval_decision else None,
        retrieval_decision.highest_calculated_rerank_score if retrieval_decision else None,
        retrieval_decision.highest_rerank_question if retrieval_decision else None,
        retrieval_decision.highest_score_passed_threshold if retrieval_decision else None,
        retrieval_decision.highest_semantic_score if retrieval_decision else None,
        retrieval_decision.highest_keyword_score if retrieval_decision else None,
        _top_score(ranked, "final_score"),
        payload.question,
        _elapsed_ms(started_at),
    )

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
    user_question_id: int,
    payload: FeedbackRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> QuestionFeedbackResponse:
    request_id = getattr(request.state, "request_id", "-")
    try:
        feedback = save_question_feedback(db, user_question_id, payload.user, payload.score)
    except LookupError as exc:
        api_logger.warning(
            "event=feedback_rejected request_id=%s user_question_id=%s user_source=%s external_user_id=%s score=%s reason=not_found",
            request_id,
            user_question_id,
            payload.user.source,
            payload.user.external_user_id,
            payload.score,
        )
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        api_logger.warning(
            "event=feedback_rejected request_id=%s user_question_id=%s user_source=%s external_user_id=%s score=%s reason=forbidden",
            request_id,
            user_question_id,
            payload.user.source,
            payload.user.external_user_id,
            payload.score,
        )
        raise HTTPException(status_code=403, detail=str(exc)) from exc

    api_logger.info(
        "event=feedback_saved request_id=%s feedback_id=%s user_question_id=%s user_source=%s external_user_id=%s score=%s",
        request_id,
        feedback.id,
        feedback.user_question_id,
        payload.user.source,
        payload.user.external_user_id,
        feedback.score,
    )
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
    payload: IngestVideoRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> IngestVideoResponse:
    request_id = getattr(request.state, "request_id", "-")
    try:
        ingested = await ingest_video_url(db, payload.video_url)
    except VideoAlreadyIngestedError as exc:
        api_logger.warning(
            "event=ingestion_rejected request_id=%s operation=ingest reason=already_ingested video_url=%r",
            request_id,
            payload.video_url,
        )
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    except RuntimeError as exc:
        api_logger.exception(
            "event=ingestion_failed request_id=%s operation=ingest video_url=%r",
            request_id,
            payload.video_url,
        )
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
    payload: IngestVideoRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> IngestVideoResponse:
    request_id = getattr(request.state, "request_id", "-")
    try:
        updated = await update_video_url(db, payload.video_url)
    except VideoNotIngestedError as exc:
        api_logger.warning(
            "event=ingestion_rejected request_id=%s operation=update reason=not_ingested video_url=%r",
            request_id,
            payload.video_url,
        )
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except RuntimeError as exc:
        api_logger.exception(
            "event=ingestion_failed request_id=%s operation=update video_url=%r",
            request_id,
            payload.video_url,
        )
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


def _elapsed_ms(started_at: float) -> float:
    return (time.perf_counter() - started_at) * 1000


def _top_score(ranked, field_name: str) -> float | None:
    if not ranked:
        return None
    return getattr(ranked[0], field_name)
