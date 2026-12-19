"""Language-model adapter for any API that follows the OpenAI chat completions format.

Works with DeepInfra, OpenRouter, a local server, and others: only the base
URL, API key and model name change, all from settings. Implements
`backend.business.answer_generation.LanguageModel`.
"""

from collections.abc import Sequence
import logging
from time import perf_counter, sleep

import httpx

from backend.business.answer_generation import ChatMessage

logger = logging.getLogger(__name__)


# Worth retrying: the next attempt (maybe on another upstream provider) can succeed.
_TRANSIENT_STATUS = {408, 409, 425, 429, 500, 502, 503, 504, 520, 522, 524, 529}


class LanguageModelError(RuntimeError):
    def __init__(self, message: str, *, transient: bool) -> None:
        super().__init__(message)
        self.transient = transient


class OpenAICompatibleModel:
    def __init__(
        self,
        base_url: str,
        api_key: str,
        model: str,
        *,
        temperature: float = 0.2,
        max_tokens: int = 800,
        timeout_seconds: float = 60.0,
        reasoning_effort: str | None = None,
        max_retries: int = 2,
        retry_backoff_seconds: float = 1.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.url = f"{base_url.rstrip('/')}/chat/completions"
        self.api_key = api_key
        self.model = model
        self.temperature = temperature
        self.max_tokens = max_tokens
        self.reasoning_effort = reasoning_effort
        self.max_retries = max_retries
        self.retry_backoff_seconds = retry_backoff_seconds
        self._client = httpx.Client(timeout=timeout_seconds, transport=transport)

    def complete(
        self,
        messages: Sequence[ChatMessage],
        *,
        max_tokens: int | None = None,
        reasoning_effort: str | None = None,
    ) -> str:
        body = {
            "model": self.model,
            "messages": [{"role": m.role, "content": m.content} for m in messages],
            "temperature": self.temperature,
            "max_tokens": max_tokens or self.max_tokens,
            "stream": False,
        }
        effort = reasoning_effort or self.reasoning_effort
        if effort:
            # "none" turns thinking off; other efforts take a share of max_tokens for it.
            body["reasoning"] = {"effort": effort}
        for attempt in range(self.max_retries + 1):
            try:
                return self._attempt(body, attempt)
            except LanguageModelError as exc:
                if not exc.transient or attempt == self.max_retries:
                    raise
                delay = self.retry_backoff_seconds * 2**attempt
                logger.warning("event=llm_retry model=%s retry=%s delay_s=%.1f error=%r", self.model, attempt + 1, delay, str(exc))
                sleep(delay)
        raise AssertionError("unreachable")

    def _attempt(self, body: dict, attempt: int) -> str:
        started_at = perf_counter()
        try:
            response = self._client.post(self.url, headers={"Authorization": f"Bearer {self.api_key}"}, json=body)
        except httpx.HTTPError as exc:
            raise _failed(f"request error: {exc!r}", transient=True, attempt=attempt) from exc
        if response.status_code >= 400:
            raise _failed(
                f"HTTP {response.status_code}: {response.text[:500]}",
                transient=response.status_code in _TRANSIENT_STATUS,
                attempt=attempt,
            )
        try:
            payload = response.json()
        except ValueError as exc:
            raise _failed(f"response is not JSON: {response.text[:500]!r}", transient=True, attempt=attempt) from exc

        # OpenRouter can answer 200 with an error in the body, or on the choice itself.
        if payload.get("error"):
            raise _failed(f"API error: {payload['error']}", transient=_transient_error(payload["error"]), attempt=attempt)
        choices = payload.get("choices") or []
        if not choices:
            raise _failed(f"no choices in the response: {str(payload)[:500]}", transient=True, attempt=attempt)
        choice = choices[0]
        message = choice.get("message") or {}
        content = message.get("content")  # never message["reasoning"]: that is the thinking, not the answer
        finish_reason = choice.get("finish_reason")
        usage = payload.get("usage") or {}
        if payload.get("provider"):
            # On a retry, let OpenRouter route to another upstream provider than the one that just failed.
            body.setdefault("provider", {})["ignore"] = [payload["provider"]]
        logger.info(
            "event=llm_finished generation_id=%s model=%s provider=%s finish_reason=%s native_finish_reason=%s "
            "prompt_tokens=%s completion_tokens=%s reasoning_tokens=%s response_chars=%s retry=%s elapsed_ms=%.2f",
            payload.get("id"),
            payload.get("model", self.model),
            payload.get("provider"),
            finish_reason,
            choice.get("native_finish_reason"),
            usage.get("prompt_tokens"),
            usage.get("completion_tokens"),
            (usage.get("completion_tokens_details") or {}).get("reasoning_tokens"),
            len(content) if isinstance(content, str) else None,
            attempt,
            _elapsed_ms(started_at),
        )

        if choice.get("error"):
            raise _failed(f"choice error: {choice['error']}", transient=_transient_error(choice["error"]), attempt=attempt, content=content)
        if message.get("refusal") or finish_reason == "content_filter":
            raise _failed(f"refused (finish_reason={finish_reason}): {message.get('refusal')}", transient=False, attempt=attempt, content=content)
        if finish_reason == "length":
            raise _failed(
                f"hit the output limit (max_tokens={body['max_tokens']}) before finishing its reply",
                transient=False,
                attempt=attempt,
                content=content,
            )
        if not isinstance(content, str) or not content.strip():
            raise _failed(f"empty reply (finish_reason={finish_reason})", transient=True, attempt=attempt, content=content)
        return content.strip()


def _failed(reason: str, *, transient: bool, attempt: int, content: object = None) -> LanguageModelError:
    # The reply is logged cut short and on failure only; the API key is never logged.
    logger.warning(
        "event=llm_failed reason=%r transient=%s retry=%s content=%r",
        reason,
        transient,
        attempt,
        content[:1000] if isinstance(content, str) else content,
    )
    return LanguageModelError(f"Language model request failed: {reason}", transient=transient)


def _transient_error(error: object) -> bool:
    code = error.get("code") if isinstance(error, dict) else None
    return not isinstance(code, int) or code in _TRANSIENT_STATUS


def _elapsed_ms(started_at: float) -> float:
    return (perf_counter() - started_at) * 1000
