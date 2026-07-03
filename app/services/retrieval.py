from dataclasses import dataclass

from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session, joinedload

from app.db.models import QuestionInterval, RetrievalResult, UserQuestion
from app.services.embeddings import get_embedding_service
from app.services.text import normalize_text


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

