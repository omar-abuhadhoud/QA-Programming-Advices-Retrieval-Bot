"""Writing the answer to a user's question from the records retrieval found.

One port describes what this module needs from the outside world; adapters in
`backend/integrations/llm/` implement it:

* `LanguageModel` takes a list of chat messages and returns the reply text.

The rules that do not change with the provider live here, with the prompt in
`prompts/answer_generation.md`: the model answers only from the retrieved
records (the question, its refined answer, and a link to the moment in the
live), in the user's language, and says so when the records do not answer the
question. Records without a refined answer are left out; with none left, the
model is not called.
"""

from collections.abc import Sequence
from dataclasses import dataclass
import logging
from typing import Protocol

from backend.business.prompts import load_prompt
from backend.data_access.models import QuestionInterval

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = load_prompt("answer_generation")

NO_RECORDS_MESSAGE = "لم أجد إجابة لهذا السؤال في جلسات الأسئلة والأجوبة المتوفرة."


@dataclass(frozen=True)
class ChatMessage:
    role: str  # "system", "user" or "assistant"
    content: str


class LanguageModel(Protocol):
    def complete(
        self,
        messages: Sequence[ChatMessage],
        *,
        max_tokens: int | None = None,
        reasoning_effort: str | None = None,
    ) -> str:
        """The model's reply to the messages. max_tokens and reasoning_effort override the defaults; raises on failure."""
        ...


@dataclass(frozen=True)
class GeneratedAnswer:
    text: str
    used_model: bool


def build_messages(question: str, records: Sequence[QuestionInterval]) -> list[ChatMessage]:
    excerpts = "\n\n".join(_excerpt(number, record) for number, record in enumerate(records, start=1))
    user_content = f"Excerpts:\n\n{excerpts}\n\nUser question:\n{question.strip()}"
    return [ChatMessage("system", SYSTEM_PROMPT), ChatMessage("user", user_content)]


def generate_answer(
    question: str,
    records: Sequence[QuestionInterval],
    model: LanguageModel,
    *,
    max_tokens: int | None = None,
    reasoning_effort: str | None = None,
) -> GeneratedAnswer:
    """Answer the question from the records. With no usable records, returns a fixed message without the model."""
    usable = [record for record in records if _is_refined(record)]
    if not usable:
        return GeneratedAnswer(text=NO_RECORDS_MESSAGE, used_model=False)
    reply = model.complete(
        build_messages(question, usable), max_tokens=max_tokens, reasoning_effort=reasoning_effort
    ).strip()
    if not reply:
        raise RuntimeError("The language model returned an empty answer")
    logger.info("event=answer_generated records=%s answer_chars=%s", len(usable), len(reply))
    return GeneratedAnswer(text=reply, used_model=True)


def _excerpt(number: int, record: QuestionInterval) -> str:
    return (
        f"[{number}] Question: {record.question_original.strip()}\n"
        f"Answer: {record.answer_refined.strip()}\n"
        f"Link: {moment_link(record)}"
    )


def _is_refined(record: QuestionInterval) -> bool:
    """Only the refined answer is given to the model, never the raw transcript."""
    return bool((record.answer_refined or "").strip())


def moment_link(record: QuestionInterval) -> str:
    url = record.video.url if record.video is not None else ""
    separator = "&" if "?" in url else "?"
    return f"{url}{separator}t={record.start_seconds}s"
