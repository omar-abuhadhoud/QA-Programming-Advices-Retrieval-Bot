"""Refining each transcribed answer: the language model cleans the transcript.

The raw transcript comes from speech recognition: misheard words, fillers,
repetitions and side talk. The language model (the `LanguageModel` port of
`answer_generation`) is given the record's question, for context, and the raw
transcript, and returns the cleaned answer. This is cleaning only, not
summarizing; the prompt is `prompts/refinement.md`. The raw transcript is kept; the refined answer, with the original
question, is what gets embedded for retrieval and given to the chat model.

Each record is its own call, so answers never mix and one failure costs only
that record; up to `concurrency` calls run at once.
"""

from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor, as_completed
from dataclasses import dataclass
import logging

from backend.business.answer_generation import ChatMessage, LanguageModel
from backend.business.prompts import load_prompt
from backend.data_access.models import (
    REFINEMENT_COMPLETED,
    REFINEMENT_FAILED,
    TRANSCRIPTION_COMPLETED,
    QuestionInterval,
)

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = load_prompt("refinement")


@dataclass
class RefinementSummary:
    completed: int = 0
    failed: int = 0


def is_refinable(interval: QuestionInterval) -> bool:
    return (
        bool((interval.question_original or "").strip())
        and interval.transcription_status == TRANSCRIPTION_COMPLETED
        and bool((interval.answer_transcript or "").strip())
    )


def refine_answer(question: str, transcript: str, model: LanguageModel, *, max_tokens: int) -> str:
    """The cleaned answer, from the question (context) and the raw transcript."""
    messages = [
        ChatMessage("system", SYSTEM_PROMPT),
        ChatMessage("user", f"Question:\n{question.strip()}\n\nAnswer transcript:\n{transcript.strip()}"),
    ]
    return model.complete(messages, max_tokens=max_tokens).strip()


def refine_records(
    intervals: Sequence[QuestionInterval],
    model: LanguageModel,
    *,
    max_tokens: int,
    concurrency: int = 1,
    on_result: Callable[[], None] | None = None,
) -> RefinementSummary:
    """Refine each transcribed record in its own call; one failure marks only that record failed.

    The calls run in up to `concurrency` threads; the records are updated, and
    `on_result` runs, in the calling thread as each call finishes, so the
    caller can save each record at once.
    """
    summary = RefinementSummary()
    refinable = [interval for interval in intervals if is_refinable(interval)]
    if not refinable:
        return summary
    with ThreadPoolExecutor(max_workers=max(1, concurrency), thread_name_prefix="refine") as pool:
        futures = {
            pool.submit(
                refine_answer, interval.question_original, interval.answer_transcript, model, max_tokens=max_tokens
            ): interval
            for interval in refinable
        }
        for future in as_completed(futures):
            interval = futures[future]
            try:
                answer = future.result()
            except Exception as exc:
                logger.warning("event=refinement_failed interval_id=%s error=%r", interval.id, str(exc))
                interval.refinement_status = REFINEMENT_FAILED
                interval.refinement_error = str(exc)
                summary.failed += 1
            else:
                interval.answer_refined = answer
                interval.refinement_status = REFINEMENT_COMPLETED
                interval.refinement_error = None
                summary.completed += 1
            if on_result is not None:
                on_result()
    logger.info("event=refinement_finished completed=%s failed=%s", summary.completed, summary.failed)
    return summary
