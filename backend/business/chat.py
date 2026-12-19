"""Chat: answer the user's message from the records retrieval finds.

The message is embedded and compared with the saved records (cosine), the
top-k records go to the language model with the answer prompt, and its reply
is the answer. No memory between messages yet: each message stands alone.
"""

from dataclasses import dataclass

from sqlalchemy.orm import Session

from backend.business.answer_generation import LanguageModel, generate_answer
from backend.business.embeddings import TextEmbedder
from backend.business.retrieval import RankedInterval, retrieve_intervals


@dataclass(frozen=True)
class ChatReply:
    answer: str
    sources: list[RankedInterval]
    used_model: bool


def reply_to_message(
    db: Session,
    message: str,
    embedder: TextEmbedder,
    model: LanguageModel,
    *,
    top_k: int,
    max_tokens: int,
    reasoning_effort: str | None = None,
) -> ChatReply:
    _, ranked = retrieve_intervals(db, message, top_k, embedder)
    generated = generate_answer(
        message,
        [item.interval for item in ranked],
        model,
        max_tokens=max_tokens,
        reasoning_effort=reasoning_effort,
    )
    return ChatReply(answer=generated.text, sources=ranked if generated.used_model else [], used_model=generated.used_model)
