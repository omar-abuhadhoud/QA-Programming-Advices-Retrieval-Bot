"""Answering a user's question: retrieve, judge confidence, and save the outcome.

The API layer calls `answer_question` and only turns the outcome into a response.
"""

from dataclasses import dataclass, field

from sqlalchemy.orm import Session

from backend.business import retrieval
from backend.business.embeddings import TextEmbedder
from backend.business.query_guard import low_confidence_message
from backend.business.retrieval import RankedInterval, RetrievalDecision, retrieve_intervals, save_retrieval_results
from backend.data_access.models import RetrievalResult, UserQuestion
from backend.data_access.repositories import questions as question_repo

PROVIDER_UNAVAILABLE_RESPONSE = "الخدمة بطيئة حاليا بسبب مزود الذكاء الاصطناعي. حاول مرة أخرى بعد قليل."


class ProviderUnavailableError(RuntimeError):
    """The embedding or reranking provider failed; nothing was saved."""


@dataclass
class AnswerOutcome:
    user_question: UserQuestion
    ranked: list[RankedInterval]
    decision: RetrievalDecision | None
    results: list[RetrievalResult] = field(default_factory=list)
    # Set when no result passed the reranker threshold.
    message: str | None = None


def answer_question(
    db: Session, question: str, limit: int, embedder: TextEmbedder, user_id: int | None = None
) -> AnswerOutcome:
    try:
        user_question, ranked = retrieve_intervals(db, question, limit, embedder)
    except RuntimeError as exc:
        raise ProviderUnavailableError(str(exc)) from exc

    user_question.user_id = user_id
    question_repo.add_question(db, user_question)
    decision = retrieval.last_retrieval_decision.get()

    message = low_confidence_message(ranked)
    if message is not None:
        db.commit()
        return AnswerOutcome(user_question, ranked, decision, message=message)

    results = save_retrieval_results(db, user_question, ranked)
    db.commit()
    return AnswerOutcome(user_question, ranked, decision, results=results)
