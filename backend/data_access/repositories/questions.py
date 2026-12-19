"""Writes for user_questions and retrieval_results."""

from sqlalchemy.orm import Session

from backend.data_access.models import QuestionInterval, RetrievalResult, UserQuestion


def add_question(db: Session, user_question: UserQuestion) -> UserQuestion:
    db.add(user_question)
    return user_question


def add_results(
    db: Session,
    user_question: UserQuestion,
    ranked: list[tuple[QuestionInterval, int]],
) -> list[RetrievalResult]:
    """Save (interval, rank) pairs for a question and flush so they get ids."""
    results = [
        RetrievalResult(user_question=user_question, interval=interval, rank=rank)
        for interval, rank in ranked
    ]
    db.add_all(results)
    db.flush()
    return results
