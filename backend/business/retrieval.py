from contextvars import ContextVar
from dataclasses import dataclass
import logging
from time import perf_counter

from sqlalchemy.orm import Session

from backend.core.config import settings
from backend.data_access.models import QuestionInterval, RetrievalResult, UserQuestion
from backend.data_access.repositories import intervals as interval_repo
from backend.data_access.repositories import questions as question_repo
from backend.business.embeddings import TextEmbedder, embed_question_text
from backend.business.reranker import get_reranker_service

logger = logging.getLogger(__name__)


@dataclass
class RankedInterval:
    interval: QuestionInterval
    rank: int
    semantic_score: float
    reranker_score: float | None  # None when RERANKER_PROVIDER=none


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


def retrieve_intervals(
    db: Session, question: str, limit: int, embedder: TextEmbedder
) -> tuple[UserQuestion, list[RankedInterval]]:
    started_at = perf_counter()
    embedding_started_at = perf_counter()
    embedding = embed_question_text(embedder, question)
    embedding_elapsed_ms = _elapsed_ms(embedding_started_at)

    user_question = UserQuestion(question_original=question)

    search_started_at = perf_counter()
    ranked = embedding_search(db, question, embedding, limit)
    search_elapsed_ms = _elapsed_ms(search_started_at)
    retrieval_decision = last_retrieval_decision.get()
    logger.info(
        "event=retrieval_finished question=%r limit=%s reranker_accepted_count=%s highest_semantic_score=%s reranker_highest_calculated_score=%s reranker_highest_score_question=%r top_accepted_rerank_score=%s embedding_elapsed_ms=%.2f search_elapsed_ms=%.2f total_elapsed_ms=%.2f",
        question,
        limit,
        len(ranked),
        retrieval_decision.highest_semantic_score if retrieval_decision else None,
        retrieval_decision.highest_calculated_rerank_score if retrieval_decision else None,
        retrieval_decision.highest_rerank_question if retrieval_decision else None,
        _top_score(ranked, "reranker_score"),
        embedding_elapsed_ms,
        search_elapsed_ms,
        _elapsed_ms(started_at),
    )
    return user_question, ranked


def embedding_search(db: Session, query: str, embedding: list[float], limit: int) -> list[RankedInterval]:
    started_at = perf_counter()
    candidate_limit = max(settings.reranker_candidate_limit, limit)

    semantic_rows = interval_repo.nearest_by_embedding(db, embedding, candidate_limit)

    if not semantic_rows:
        last_retrieval_decision.set(RetrievalDecision(None, settings.reranker_score_threshold))
        logger.info(
            "event=reranker_filter_finished query=%r limit=%s candidate_limit=%s embedding_candidate_count=0 reranker_acceptance_threshold=%s reranker_highest_calculated_score=None reranker_highest_score_question=None reranker_highest_score_passed_threshold=False reranker_accepted_count=0 highest_semantic_score=None elapsed_ms=%.2f",
            query,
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
        for interval in interval_repo.get_many_with_video(db, semantic_ids)
    }

    ordered_candidates = [intervals[interval_id] for interval_id in semantic_ids if interval_id in intervals]
    if settings.reranker_provider == "none":
        last_retrieval_decision.set(
            RetrievalDecision(None, settings.reranker_score_threshold, highest_semantic_score=highest_semantic_score)
        )
        ranked = [
            RankedInterval(interval=interval, rank=rank, semantic_score=semantic_scores[interval.id], reranker_score=None)
            for rank, interval in enumerate(ordered_candidates[:limit], start=1)
        ]
        logger.info(
            "event=semantic_search_finished query=%r limit=%s candidate_count=%s returned=%s highest_semantic_score=%s elapsed_ms=%.2f",
            query,
            limit,
            len(semantic_rows),
            len(ranked),
            highest_semantic_score,
            _elapsed_ms(started_at),
        )
        return ranked
    documents = [_reranker_document(interval) for interval in ordered_candidates]
    rerank_started_at = perf_counter()
    rerank_scores = get_reranker_service().rerank(query, documents)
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
                reranker_score=rerank_score.score,
            )
        )
    for item in ranked:
        logger.info(
            "event=retrieval_result_scored interval_id=%s rank=%s semantic_score=%s reranker_score=%s question=%r",
            item.interval.id,
            item.rank,
            item.semantic_score,
            item.reranker_score,
            item.interval.question_original,
        )
    logger.info(
        "event=reranker_filter_finished query=%r limit=%s candidate_limit=%s embedding_candidate_count=%s reranker_acceptance_threshold=%s reranker_highest_calculated_score=%s reranker_highest_score_question=%r reranker_highest_score_passed_threshold=%s reranker_accepted_count=%s highest_semantic_score=%s top_accepted_rerank_score=%s rerank_elapsed_ms=%.2f elapsed_ms=%.2f",
        query,
        limit,
        candidate_limit,
        len(semantic_rows),
        settings.reranker_score_threshold,
        highest_calculated_rerank_score,
        highest_rerank_question,
        decision.highest_score_passed_threshold,
        len(ranked),
        highest_semantic_score,
        _top_score(ranked, "reranker_score"),
        rerank_elapsed_ms,
        _elapsed_ms(started_at),
    )
    return ranked


def save_retrieval_results(db: Session, user_question: UserQuestion, ranked: list[RankedInterval]) -> list[RetrievalResult]:
    results = question_repo.add_results(db, user_question, [(item.interval, item.rank) for item in ranked])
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
