import logging
import time

from fastapi import APIRouter, Depends, Request
from sqlalchemy.orm import Session

from backend.api.dependencies import get_db, request_id, require_api_key
from backend.api.schemas import AskQuestionRequest, AskQuestionResponse, RetrievalResultResponse
from backend.business.questions import PROVIDER_UNAVAILABLE_RESPONSE, ProviderUnavailableError, answer_question
from backend.integrations.embeddings import get_embedder

router = APIRouter(tags=["questions"])
logger = logging.getLogger(__name__)
api_logger = logging.getLogger("backend.api.access")


@router.post("/questions/ask", response_model=AskQuestionResponse, dependencies=[Depends(require_api_key)])
def ask_question(
    payload: AskQuestionRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> AskQuestionResponse:
    started_at = time.perf_counter()
    req_id = request_id(request)
    source = payload.user.source if payload.user else "-"
    external_user_id = payload.user.external_user_id if payload.user else "-"
    api_logger.info(
        "event=question_received request_id=%s user_source=%s external_user_id=%s limit=%s question=%r",
        req_id,
        source,
        external_user_id,
        payload.limit,
        payload.question,
    )

    try:
        outcome = answer_question(db, payload.question, payload.limit, get_embedder())
    except ProviderUnavailableError:
        logger.exception(
            "event=question_failed request_id=%s user_source=%s external_user_id=%s question=%r elapsed_ms=%.2f",
            req_id,
            source,
            external_user_id,
            payload.question,
            _elapsed_ms(started_at),
        )
        return AskQuestionResponse(results=[], message=PROVIDER_UNAVAILABLE_RESPONSE)

    decision = outcome.decision
    accepted = outcome.message is None
    api_logger.info(
        "event=%s request_id=%s user_question_id=%s user_source=%s external_user_id=%s outcome=%s reranker_accepted_count=%s reranker_acceptance_threshold=%s reranker_highest_calculated_score=%s reranker_highest_score_question=%r reranker_highest_score_passed_threshold=%s highest_semantic_score=%s top_accepted_rerank_score=%s question=%r elapsed_ms=%.2f",
        "question_answered_by_reranker" if accepted else "question_rejected_by_reranker",
        req_id,
        outcome.user_question.id,
        source,
        external_user_id,
        "reranker_accepted" if accepted else "reranker_below_threshold",
        len(outcome.results) if accepted else len(outcome.ranked),
        decision.reranker_threshold if decision else None,
        decision.highest_calculated_rerank_score if decision else None,
        decision.highest_rerank_question if decision else None,
        decision.highest_score_passed_threshold if decision else None,
        decision.highest_semantic_score if decision else None,
        outcome.ranked[0].reranker_score if outcome.ranked else None,
        payload.question,
        _elapsed_ms(started_at),
    )

    if not accepted:
        return AskQuestionResponse(results=[], message=outcome.message)

    return AskQuestionResponse(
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
            )
            for result in outcome.results
        ],
    )


def _timestamp_url(youtube_video_id: str, start_seconds: int) -> str:
    return f"https://youtu.be/{youtube_video_id}?t={start_seconds}"


def _elapsed_ms(started_at: float) -> float:
    return (time.perf_counter() - started_at) * 1000
