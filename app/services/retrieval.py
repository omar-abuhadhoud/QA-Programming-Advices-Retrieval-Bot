from contextvars import ContextVar
from dataclasses import dataclass
import logging
from time import perf_counter

from sqlalchemy import desc, func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.core.config import settings
from app.db.models import QuestionInterval, RetrievalResult, UserQuestion
from app.services.embeddings import get_embedding_service
from app.services.reranker import get_reranker_service
from app.services.text import extract_meaningful_tokens, normalize_text

logger = logging.getLogger(__name__)


@dataclass
class RankedInterval:
    interval: QuestionInterval
    rank: int
    semantic_score: float
    keyword_score: float
    final_score: float


@dataclass(frozen=True)
class RetrievalDecision:
    highest_calculated_rerank_score: float | None
    reranker_threshold: float
    highest_rerank_question: str | None = None
    highest_semantic_score: float | None = None
    highest_keyword_score: float | None = None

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
    normalized = normalize_text(question)
    embedding_started_at = perf_counter()
    embedding = get_embedding_service().embed_query(normalized)
    embedding_elapsed_ms = _elapsed_ms(embedding_started_at)

    user_question = UserQuestion(
        question_original=question,
        question_normalized=normalized,
        embedding=embedding,
    )

    search_started_at = perf_counter()
    ranked = hybrid_search(db, normalized, embedding, limit)
    search_elapsed_ms = _elapsed_ms(search_started_at)
    retrieval_decision = last_retrieval_decision.get()
    logger.info(
        "event=retrieval_finished question=%r normalized_question=%r limit=%s reranker_accepted_count=%s highest_semantic_score=%s highest_keyword_score=%s reranker_highest_calculated_score=%s reranker_highest_score_question=%r top_accepted_rerank_score=%s embedding_elapsed_ms=%.2f search_elapsed_ms=%.2f total_elapsed_ms=%.2f",
        question,
        normalized,
        limit,
        len(ranked),
        retrieval_decision.highest_semantic_score if retrieval_decision else None,
        retrieval_decision.highest_keyword_score if retrieval_decision else None,
        retrieval_decision.highest_calculated_rerank_score if retrieval_decision else None,
        retrieval_decision.highest_rerank_question if retrieval_decision else None,
        _top_score(ranked, "final_score"),
        embedding_elapsed_ms,
        search_elapsed_ms,
        _elapsed_ms(started_at),
    )
    return user_question, ranked


def has_indexed_question_keyword_match(db: Session, question: str) -> bool:
    normalized = normalize_text(question)
    if not normalized:
        return False

    tokens = extract_meaningful_tokens(normalized)
    if not tokens:
        return False

    token_match_count = _count_indexed_token_matches(db, tokens)
    required_matches = min(max(settings.indexed_question_guard_min_token_matches, 1), len(tokens))
    is_match = token_match_count >= required_matches
    logger.info(
        "event=indexed_question_guard_checked input=%r required_token_matches=%s token_matches=%s tokens=%s matched=%s",
        question,
        required_matches,
        token_match_count,
        tokens,
        is_match,
    )
    return is_match


def _count_indexed_token_matches(db: Session, tokens: list[str]) -> int:
    if not tokens:
        return 0

    count = 0
    for token in tokens:
        conditions = [
            QuestionInterval.question_normalized == token,
            QuestionInterval.question_normalized.like(f"{token} %"),
            QuestionInterval.question_normalized.like(f"% {token}"),
            QuestionInterval.question_normalized.like(f"% {token} %"),
        ]
        if _is_technical_token(token):
            conditions.append(QuestionInterval.question_normalized.like(f"%{token}%"))

        exists_for_token = db.scalar(
            select(QuestionInterval.id)
            .where(or_(*conditions))
            .limit(1)
        )
        if exists_for_token is not None:
            count += 1
    return count


def _is_technical_token(token: str) -> bool:
    return any(char in token for char in ("#", "+", ".", "-", "/")) or any(char.isdigit() for char in token)


def hybrid_search(db: Session, normalized_query: str, embedding: list[float], limit: int) -> list[RankedInterval]:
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
            "event=reranker_filter_finished normalized_query=%r limit=%s candidate_limit=%s semantic_candidate_count=0 reranker_acceptance_threshold=%s reranker_highest_calculated_score=None reranker_highest_score_question=None reranker_highest_score_passed_threshold=False reranker_accepted_count=0 highest_semantic_score=None highest_keyword_score=None elapsed_ms=%.2f",
            normalized_query,
            limit,
            candidate_limit,
            settings.reranker_score_threshold,
            _elapsed_ms(started_at),
        )
        return []

    keyword_rows = db.execute(
        select(
            QuestionInterval.id,
            func.similarity(QuestionInterval.question_normalized, normalized_query).label("keyword_score"),
        )
        .where(func.similarity(QuestionInterval.question_normalized, normalized_query) > 0)
        .order_by(desc("keyword_score"))
        .limit(candidate_limit)
    ).all()

    scores: dict[int, dict[str, float]] = {}
    for row in semantic_rows:
        row_scores = scores.setdefault(row.id, {"semantic": 0.0, "keyword": 0.0})
        row_scores["semantic"] = float(row.semantic_score or 0.0)

    for row in keyword_rows:
        row_scores = scores.setdefault(row.id, {"semantic": 0.0, "keyword": 0.0})
        row_scores["keyword"] = float(row.keyword_score or 0.0)

    highest_semantic_score = max((score["semantic"] for score in scores.values()), default=None)
    highest_keyword_score = max((score["keyword"] for score in scores.values()), default=None)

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
        highest_keyword_score,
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
        score = scores[interval.id]
        ranked.append(
            RankedInterval(
                interval=interval,
                rank=rank,
                semantic_score=score["semantic"],
                keyword_score=score["keyword"],
                final_score=rerank_score.score,
            )
    )
    logger.info(
        "event=reranker_filter_finished normalized_query=%r limit=%s candidate_limit=%s semantic_candidate_count=%s keyword_candidate_count=%s reranker_acceptance_threshold=%s reranker_highest_calculated_score=%s reranker_highest_score_question=%r reranker_highest_score_passed_threshold=%s reranker_accepted_count=%s highest_semantic_score=%s highest_keyword_score=%s top_accepted_rerank_score=%s rerank_elapsed_ms=%.2f elapsed_ms=%.2f",
        normalized_query,
        limit,
        candidate_limit,
        len(semantic_rows),
        len(keyword_rows),
        settings.reranker_score_threshold,
        highest_calculated_rerank_score,
        highest_rerank_question,
        decision.highest_score_passed_threshold,
        len(ranked),
        highest_semantic_score,
        highest_keyword_score,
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
            keyword_score=item.keyword_score,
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
