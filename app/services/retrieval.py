from dataclasses import dataclass
import logging

from sqlalchemy import desc, func, or_, select
from sqlalchemy.orm import Session, joinedload

from app.core.config import settings
from app.db.models import QuestionInterval, RetrievalResult, UserQuestion
from app.services.embeddings import get_embedding_service
from app.services.text import extract_meaningful_tokens, normalize_text

logger = logging.getLogger(__name__)


@dataclass
class RankedInterval:
    interval: QuestionInterval
    rank: int
    semantic_score: float
    keyword_score: float
    final_score: float


def retrieve_intervals(db: Session, question: str, limit: int) -> tuple[UserQuestion, list[RankedInterval]]:
    normalized = normalize_text(question)
    embedding = get_embedding_service().embed_query(normalized)

    user_question = UserQuestion(
        question_original=question,
        question_normalized=normalized,
        embedding=embedding,
    )

    ranked = hybrid_search(db, normalized, embedding, limit)
    return user_question, ranked


def has_indexed_question_keyword_match(db: Session, question: str) -> bool:
    normalized = normalize_text(question)
    if not normalized:
        return False

    tokens = extract_meaningful_tokens(normalized)
    best_score = db.scalar(
        select(func.max(func.similarity(QuestionInterval.question_normalized, normalized)))
    )
    token_match_count = _count_indexed_token_matches(db, tokens)
    score = float(best_score or 0.0)
    similarity_match = score >= settings.indexed_question_guard_similarity_threshold
    token_match = token_match_count >= min(settings.indexed_question_guard_min_token_matches, len(tokens) or 1)
    is_match = similarity_match or token_match
    logger.info(
        "Indexed question guard input=%r best_keyword_score=%.4f similarity_threshold=%.4f token_matches=%s tokens=%s matched=%s",
        question,
        score,
        settings.indexed_question_guard_similarity_threshold,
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
    candidate_limit = max(limit * 4, 20)

    semantic_rows = db.execute(
        select(
            QuestionInterval.id,
            (1 - QuestionInterval.embedding.cosine_distance(embedding)).label("semantic_score"),
        )
        .order_by(QuestionInterval.embedding.cosine_distance(embedding))
        .limit(candidate_limit)
    ).all()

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
    for idx, row in enumerate(semantic_rows, start=1):
        row_scores = scores.setdefault(row.id, {"semantic": 0.0, "keyword": 0.0, "rrf": 0.0})
        row_scores["semantic"] = float(row.semantic_score or 0.0)
        row_scores["rrf"] += 1.0 / (60 + idx)

    for idx, row in enumerate(keyword_rows, start=1):
        row_scores = scores.setdefault(row.id, {"semantic": 0.0, "keyword": 0.0, "rrf": 0.0})
        row_scores["keyword"] = float(row.keyword_score or 0.0)
        row_scores["rrf"] += 1.0 / (60 + idx)

    if not scores:
        return []

    intervals = {
        interval.id: interval
        for interval in db.scalars(
            select(QuestionInterval)
            .options(joinedload(QuestionInterval.video))
            .where(QuestionInterval.id.in_(scores.keys()))
        )
    }
    ordered_ids = sorted(scores, key=lambda interval_id: scores[interval_id]["rrf"], reverse=True)[:limit]

    ranked: list[RankedInterval] = []
    for rank, interval_id in enumerate(ordered_ids, start=1):
        score = scores[interval_id]
        ranked.append(
            RankedInterval(
                interval=intervals[interval_id],
                rank=rank,
                semantic_score=score["semantic"],
                keyword_score=score["keyword"],
                final_score=score["rrf"],
            )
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
    return results
