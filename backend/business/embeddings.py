"""Embedding questions, independent of the embedding provider.

One port describes what this module needs from the outside world; adapters in
`backend/integrations/embeddings/` implement it:

* `TextEmbedder` takes a batch of texts and returns one vector per text, in
  the same order.

The rules that do not change with the provider live here:

* a saved record is embedded only once it has its original question and the
  refined (cleaned) transcript of its answer, as one document:

      question: <original question>
      answer: <refined answer>

* text is put in the same canonical form whether it is saved or asked;
* a video's records are embedded in batches that are saved one by one.
"""

from collections.abc import Callable, Sequence
import logging
from typing import Protocol

from backend.business.text import normalize_text
from backend.data_access.models import REFINEMENT_COMPLETED, QuestionInterval

logger = logging.getLogger(__name__)


class TextEmbedder(Protocol):
    def embed_texts(self, texts: Sequence[str]) -> list[list[float]]:
        """Return one vector per text, in the same order. Raises if the provider fails."""
        ...


def canonical_question(text: str) -> str:
    """The canonical form of a question (or of an answer), used for both saved and asked text."""
    canonical = normalize_text(text)
    if not canonical:
        raise RuntimeError("Question is empty after canonical normalization")
    return canonical


def question_answer_document(question: str, answer: str) -> str:
    """The text a saved record is embedded as: its question, then its answer on the next line."""
    canonical_answer = normalize_text(answer)
    if not canonical_answer:
        raise RuntimeError("Answer is empty after canonical normalization")
    return f"question: {canonical_question(question)}\nanswer: {canonical_answer}"


def is_embeddable(interval: QuestionInterval) -> bool:
    """A record is embedded only when it has both its original question and its refined answer."""
    return (
        bool((interval.question_original or "").strip())
        and interval.refinement_status == REFINEMENT_COMPLETED
        and bool((interval.answer_refined or "").strip())
    )


def embed_question_texts(embedder: TextEmbedder, questions: Sequence[str]) -> list[list[float]]:
    if not questions:
        return []
    vectors = embedder.embed_texts([canonical_question(question) for question in questions])
    if len(vectors) != len(questions):
        raise RuntimeError(f"Embedder returned {len(vectors)} vectors for {len(questions)} questions")
    return vectors


def embed_question_text(embedder: TextEmbedder, question: str) -> list[float]:
    return embed_question_texts(embedder, [question])[0]


def embed_records(
    intervals: Sequence[QuestionInterval],
    embedder: TextEmbedder,
    *,
    batch_size: int,
    on_batch: Callable[[int], None] | None = None,
) -> int:
    """Embed each record's question and answer together, in batches; `on_batch(count)` runs after each batch.

    Records not refined yet are skipped. Returns how many records
    were embedded. Raises if the provider fails; earlier batches keep their vectors.
    """
    ready = [interval for interval in intervals if is_embeddable(interval)]
    done = 0
    for start in range(0, len(ready), max(batch_size, 1)):
        batch = ready[start : start + batch_size]
        documents = [question_answer_document(i.question_original, i.answer_refined) for i in batch]
        vectors = embedder.embed_texts(documents)
        if len(vectors) != len(batch):
            raise RuntimeError(f"Embedder returned {len(vectors)} vectors for {len(batch)} records")
        for interval, vector in zip(batch, vectors, strict=True):
            interval.embedding = vector
        done += len(batch)
        if on_batch is not None:
            on_batch(len(batch))
        logger.info("event=record_embedding_progress completed=%s total=%s", done, len(ready))
    return done
