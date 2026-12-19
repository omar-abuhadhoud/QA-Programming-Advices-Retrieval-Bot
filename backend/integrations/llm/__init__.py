"""Picks the language-model adapter from settings.

To add a provider: write a class with `complete(messages)` (see
`backend.business.answer_generation.LanguageModel`) in this package, then
return it below for its `LLM_PROVIDER` name. Business code does not change.
"""

from functools import lru_cache

from backend.business.answer_generation import LanguageModel
from backend.core.config import settings
from backend.integrations.llm.openai_compatible import OpenAICompatibleModel


@lru_cache
def get_language_model() -> LanguageModel | None:
    provider = settings.llm_provider.strip().lower()
    if provider in ("", "none"):
        return None
    if provider == "openai_compatible":
        if not settings.llm_model or not settings.llm_api_key:
            raise RuntimeError("LLM_MODEL and LLM_API_KEY are required for LLM_PROVIDER=openai_compatible")
        return OpenAICompatibleModel(
            settings.llm_base_url,
            settings.llm_api_key,
            settings.llm_model,
            temperature=settings.llm_temperature,
            max_tokens=settings.llm_max_tokens,
            timeout_seconds=settings.llm_timeout_seconds,
            reasoning_effort=settings.llm_reasoning_effort or None,
        )
    raise RuntimeError(f"Unknown LLM_PROVIDER: {settings.llm_provider!r}")
