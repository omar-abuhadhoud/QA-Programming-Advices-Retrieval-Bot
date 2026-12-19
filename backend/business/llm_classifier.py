from functools import lru_cache
import logging
from time import perf_counter

import httpx

from backend.core.config import settings

OPENROUTER_CHAT_COMPLETIONS_URL = "https://openrouter.ai/api/v1/chat/completions"
RELATED_LABEL = "R"
VALID_LABELS = {"G", "U", "P", "R"}
logger = logging.getLogger(__name__)

SYSTEM_PROMPT = """You are a strict input classifier for a programming/courses assistant.

You will be given a single user input, which may be in English, Arabic, or a mix of both.

Classify it into exactly one of these categories and respond with ONLY the single corresponding letter (G, U, P, or R). No punctuation, no explanation, no extra text.

G = Gibberish. The input is not a coherent, valid question or request at all.
U = Unrelated. The input is coherent, but not about programming, software, computer science, or courses/learning in these areas.
P = Possibly related. The input could plausibly relate to programming or courses, but is ambiguous or lacks enough context.
R = Related. The input is clearly about programming, software development, coding, computer science, or courses/learning in these areas.

Treat course/navigation questions for a programming curriculum as R, even if short. Examples:
- ما هي خارطة الويب
- خارطة الويب
- web roadmap
- ما هي خارطة تعلم البرمجة
- ما هي الكورسات
- تعلم الويب
- frontend roadmap
- backend roadmap

Treat web as R when it refers to the web field, web development, a web roadmap, or a programming course topic.

Respond with exactly one character: G, U, P, or R.
"""


class LLMClassifier:
    def __init__(self, model_name: str, openrouter_api_key: str, max_tokens: int = 4) -> None:
        self.model_name = model_name
        self.openrouter_api_key = openrouter_api_key
        self.max_tokens = max_tokens
        self._client = httpx.Client(timeout=20)

    def classify(self, user_input: str) -> str:
        if not self.openrouter_api_key:
            logger.error("event=llm_classifier_failed model=%s reason=missing_api_key", self.model_name)
            raise RuntimeError("OPENROUTER_API_KEY is required for LLM classification")

        started_at = perf_counter()
        logger.info("event=llm_classifier_started input=%r model=%s", user_input, self.model_name)
        try:
            response = self._client.post(
                OPENROUTER_CHAT_COMPLETIONS_URL,
                headers={
                    "Authorization": f"Bearer {self.openrouter_api_key}",
                    "Content-Type": "application/json",
                    "X-OpenRouter-Title": "YouTube Live QA Bot",
                },
                json={
                    "model": self.model_name,
                    "temperature": 0,
                    "max_tokens": self.max_tokens,
                    "messages": [
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user", "content": user_input},
                    ],
                },
            )
            response.raise_for_status()
            payload = response.json()
            content = payload["choices"][0]["message"]["content"].strip().upper()
        except httpx.HTTPStatusError as exc:
            logger.exception(
                "event=llm_classifier_failed input=%r model=%s status_code=%s elapsed_ms=%.1f",
                user_input,
                self.model_name,
                exc.response.status_code,
                _elapsed_ms(started_at),
            )
            raise RuntimeError("LLM classification failed") from exc
        except (httpx.HTTPError, KeyError, IndexError, TypeError) as exc:
            logger.exception(
                "event=llm_classifier_failed input=%r model=%s elapsed_ms=%.1f",
                user_input,
                self.model_name,
                _elapsed_ms(started_at),
            )
            raise RuntimeError("LLM classification failed") from exc

        for char in content:
            if char in VALID_LABELS:
                usage = payload.get("usage") or {}
                logger.info(
                    "event=llm_classifier_finished input=%r label=%s model=%s prompt_tokens=%s completion_tokens=%s total_tokens=%s elapsed_ms=%.1f",
                    user_input,
                    char,
                    self.model_name,
                    usage.get("prompt_tokens"),
                    usage.get("completion_tokens"),
                    usage.get("total_tokens"),
                    _elapsed_ms(started_at),
                )
                return char
        logger.warning(
            "event=llm_classifier_unexpected_content input=%r content=%r model=%s elapsed_ms=%.1f",
            user_input,
            content,
            self.model_name,
            _elapsed_ms(started_at),
        )
        return "G"


@lru_cache
def get_llm_classifier() -> LLMClassifier:
    return LLMClassifier(
        settings.llm_classifier_model_name,
        settings.openrouter_api_key,
        settings.llm_classifier_max_tokens,
    )


def _elapsed_ms(started_at: float) -> float:
    return (perf_counter() - started_at) * 1000
