from contextvars import ContextVar
from dataclasses import dataclass
import logging
from time import perf_counter

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.core.config import settings
from app.db.models import QuestionInterval, RetrievalResult, UserQuestion
from app.services.embedding_registry import assert_embedding_configuration
from app.services.embeddings import get_embedding_service
from app.services.reranker import get_reranker_service
from app.services.text import normalize_text

logger = logging.getLogger(__name__)


@dataclass
class RankedInterval:
    interval: QuestionInterval
    rank: int
    semantic_score: float
    final_score: float


@dataclass(frozen=True)
class RetrievalDecision:
    highest_calculated_rerank_score: float | None
    reranker_threshold: float
    highest_rerank_question: str | None = None
    highest_semantic_score: float | None = None

    @property
    def highest_score_passed_threshold(self) -> bool:
        return (
            self.highest_calculated_rerank_score is not None
            and self.highest_calculated_rerank_score >= self.reranker_threshold
        )


last_retrieval_decision: ContextVar[RetrievalDecision | None] = ContextVar(
    "last_retrieval_decision",
    default=None,
)


def retrieve_intervals(db: Session, question: str, limit: int) -> tuple[UserQuestion, list[RankedInterval]]:
    started_at = perf_counter()
    assert_embedding_configuration(db)
    normalized = normalize_text(question)
    embedding_started_at = perf_counter()
    embedding = get_embedding_service().embed_question(question)
    embedding_elapsed_ms = _elapsed_ms(embedding_started_at)

    user_question = UserQuestion(
        question_original=question,
        question_normalized=normalized,
        embedding=embedding,
    )

    search_started_at = perf_counter()
    ranked = embedding_search(db, normalized, embedding, limit)
    search_elapsed_ms = _elapsed_ms(search_started_at)
    retrieval_decision = last_retrieval_decision.get()
    logger.info(
        "event=retrieval_finished question=%r normalized_question=%r limit=%s reranker_accepted_count=%s highest_semantic_score=%s reranker_highest_calculated_score=%s reranker_highest_score_question=%r top_accepted_rerank_score=%s embedding_elapsed_ms=%.2f search_elapsed_ms=%.2f total_elapsed_ms=%.2f",
        question,
        normalized,
        limit,
        len(ranked),
        retrieval_decision.highest_semantic_score if retrieval_decision else None,
        retrieval_decision.highest_calculated_rerank_score if retrieval_decision else None,
        retrieval_decision.highest_rerank_question if retrieval_decision else None,
        _top_score(ranked, "final_score"),
        embedding_elapsed_ms,
        search_elapsed_ms,
        _elapsed_ms(started_at),
    )
    return user_question, ranked


def embedding_search(db: Session, normalized_query: str, embedding: list[float], limit: int) -> list[RankedInterval]:
    started_at = perf_counter()
    candidate_limit = max(settings.reranker_candidate_limit, limit)

    semantic_rows = db.execute(
        select(
            QuestionInterval.id,
            (1 - QuestionInterval.embedding.cosine_distance(embedding)).label("semantic_score"),
        )
        .order_by(QuestionInterval.embedding.cosine_distance(embedding))
        .limit(candidate_limit)
    ).all()

    if not semantic_rows:
        last_retrieval_decision.set(RetrievalDecision(None, settings.reranker_score_threshold))
        logger.info(
            "event=reranker_filter_finished normalized_query=%r limit=%s candidate_limit=%s embedding_candidate_count=0 reranker_acceptance_threshold=%s reranker_highest_calculated_score=None reranker_highest_score_question=None reranker_highest_score_passed_threshold=False reranker_accepted_count=0 highest_semantic_score=None elapsed_ms=%.2f",
            normalized_query,
            limit,
            candidate_limit,
            settings.reranker_score_threshold,
            _elapsed_ms(started_at),
        )
        return []

    semantic_scores = {
        row.id: float(row.semantic_score or 0.0)
        for row in semantic_rows
    }
    highest_semantic_score = max(semantic_scores.values(), default=None)

    semantic_ids = [row.id for row in semantic_rows]
    intervals = {
        interval.id: interval
        for interval in db.scalars(
            select(QuestionInterval)
            .options(joinedload(QuestionInterval.video))
            .where(QuestionInterval.id.in_(semantic_ids))
        )
    }

    ordered_candidates = [intervals[interval_id] for interval_id in semantic_ids if interval_id in intervals]
    documents = [_reranker_document(interval) for interval in ordered_candidates]
    rerank_started_at = perf_counter()
    rerank_scores = get_reranker_service().rerank(normalized_query, documents)
    rerank_elapsed_ms = _elapsed_ms(rerank_started_at)
    highest_rerank = max(rerank_scores, key=lambda score: score.score, default=None)
    highest_calculated_rerank_score = highest_rerank.score if highest_rerank else None
    highest_rerank_question = (
        ordered_candidates[highest_rerank.index].question_original
        if highest_rerank is not None and highest_rerank.index < len(ordered_candidates)
        else None
    )
    decision = RetrievalDecision(
        highest_calculated_rerank_score,
        settings.reranker_score_threshold,
        highest_rerank_question,
        highest_semantic_score,
    )
    last_retrieval_decision.set(decision)

    accepted = [
        score
        for score in rerank_scores
        if score.score >= settings.reranker_score_threshold
    ]
    accepted.sort(key=lambda score: score.score, reverse=True)
    accepted = accepted[:limit]

    ranked: list[RankedInterval] = []
    for rank, rerank_score in enumerate(accepted, start=1):
        interval = ordered_candidates[rerank_score.index]
        ranked.append(
            RankedInterval(
                interval=interval,
                rank=rank,
                semantic_score=semantic_scores[interval.id],
                final_score=rerank_score.score,
            )
    )
    logger.info(
        "event=reranker_filter_finished normalized_query=%r limit=%s candidate_limit=%s embedding_candidate_count=%s reranker_acceptance_threshold=%s reranker_highest_calculated_score=%s reranker_highest_score_question=%r reranker_highest_score_passed_threshold=%s reranker_accepted_count=%s highest_semantic_score=%s top_accepted_rerank_score=%s rerank_elapsed_ms=%.2f elapsed_ms=%.2f",
        normalized_query,
        limit,
        candidate_limit,
        len(semantic_rows),
        settings.reranker_score_threshold,
        highest_calculated_rerank_score,
        highest_rerank_question,
        decision.highest_score_passed_threshold,
        len(ranked),
        highest_semantic_score,
        _top_score(ranked, "final_score"),
        rerank_elapsed_ms,
        _elapsed_ms(started_at),
    )
    return ranked


def save_retrieval_results(db: Session, user_question: UserQuestion, ranked: list[RankedInterval]) -> list[RetrievalResult]:
    results: list[RetrievalResult] = []
    for item in ranked:
        result = RetrievalResult(
            user_question=user_question,
            interval=item.interval,
            rank=item.rank,
            semantic_score=item.semantic_score,
            final_score=item.final_score,
        )
        db.add(result)
        results.append(result)
    db.flush()
    logger.info(
        "event=retrieval_results_saved user_question_id=%s result_count=%s",
        user_question.id,
        len(results),
    )
    return results


def _elapsed_ms(started_at: float) -> float:
    return (perf_counter() - started_at) * 1000


def _top_score(ranked: list[RankedInterval], field_name: str) -> float | None:
    if not ranked:
        return None
    return getattr(ranked[0], field_name)


def _reranker_document(interval: QuestionInterval) -> str:
    return interval.question_original
