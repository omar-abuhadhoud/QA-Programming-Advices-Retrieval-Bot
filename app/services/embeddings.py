import hashlib
import logging
import math
from dataclasses import dataclass
from functools import lru_cache
from time import perf_counter

import httpx

from app.core.config import settings

OPENROUTER_EMBEDDINGS_URL = "https://openrouter.ai/api/v1/embeddings"
DEEPINFRA_EMBEDDINGS_URL = "https://api.deepinfra.com/v1/openai/embeddings"
logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class EmbeddingUsage:
    provider: str
    model: str
    input_count: int
    prompt_tokens: int | None = None
    total_tokens: int | None = None
    cost: float | None = None


class EmbeddingService:
    def __init__(
        self,
        provider: str,
        model_name: str,
        dimension: int,
        openrouter_api_key: str = "",
        deepinfra_api_key: str = "",
    ) -> None:
        self.provider = provider
        self.model_name = model_name
        self.dimension = dimension
        self.openrouter_api_key = openrouter_api_key
        self.deepinfra_api_key = deepinfra_api_key
        self._client = httpx.Client(timeout=60)
        self.last_usage: EmbeddingUsage | None = None

    def embed_query(self, text: str) -> list[float]:
        return self.embed_queries([text])[0]

    def embed_passage(self, text: str) -> list[float]:
        return self.embed_passages([text])[0]

    def embed_queries(self, texts: list[str]) -> list[list[float]]:
        return self._embed_many(texts)

    def embed_passages(self, texts: list[str]) -> list[list[float]]:
        return self._embed_many(texts)

    def _embed_many(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []

        if self.provider == "fake":
            logger.debug(
                "event=embedding_started provider=fake model=%s input_count=%s dimension=%s",
                self.model_name,
                len(texts),
                self.dimension,
            )
            self.last_usage = EmbeddingUsage(provider="fake", model=self.model_name, input_count=len(texts), cost=0.0)
            return [self._fake_embedding(text) for text in texts]

        if self.provider == "deepinfra":
            return self._deepinfra_embeddings(texts)

        if self.provider == "openrouter":
            return self._openrouter_embeddings(texts)

        raise RuntimeError(
            f"Unsupported embedding provider '{self.provider}'. Use 'deepinfra', 'openrouter', or 'fake'."
        )

    def _openrouter_embeddings(self, texts: list[str]) -> list[list[float]]:
        if not self.openrouter_api_key:
            logger.error("event=embedding_failed provider=openrouter model=%s reason=missing_api_key", self.model_name)
            raise RuntimeError("OPENROUTER_API_KEY is required for OpenRouter embeddings")

        started_at = perf_counter()
        try:
            response = self._client.post(
                OPENROUTER_EMBEDDINGS_URL,
                headers={
                    "Authorization": f"Bearer {self.openrouter_api_key}",
                    "Content-Type": "application/json",
                    "X-OpenRouter-Title": "YouTube Live QA Bot",
                },
                json={
                    "model": self.model_name,
                    "input": texts,
                },
            )
            response.raise_for_status()
        except httpx.TimeoutException as exc:
            logger.exception(
                "event=embedding_failed provider=openrouter model=%s input_count=%s reason=timeout elapsed_ms=%.2f",
                self.model_name,
                len(texts),
                _elapsed_ms(started_at),
            )
            raise RuntimeError("Embedding provider timed out") from exc
        except httpx.HTTPError as exc:
            status_code = exc.response.status_code if isinstance(exc, httpx.HTTPStatusError) else None
            logger.exception(
                "event=embedding_failed provider=openrouter model=%s input_count=%s status_code=%s elapsed_ms=%.2f",
                self.model_name,
                len(texts),
                status_code,
                _elapsed_ms(started_at),
            )
            raise RuntimeError("Embedding provider request failed") from exc

        payload = response.json()
        data = payload.get("data") or []
        if len(data) != len(texts):
            logger.error(
                "event=embedding_failed provider=openrouter model=%s input_count=%s returned_count=%s reason=count_mismatch elapsed_ms=%.2f",
                self.model_name,
                len(texts),
                len(data),
                _elapsed_ms(started_at),
            )
            raise RuntimeError(f"OpenRouter returned {len(data)} embeddings for {len(texts)} inputs")
        if any("embedding" not in item for item in data):
            logger.error(
                "event=embedding_failed provider=openrouter model=%s input_count=%s reason=missing_embedding elapsed_ms=%.2f",
                self.model_name,
                len(texts),
                _elapsed_ms(started_at),
            )
            raise RuntimeError("OpenRouter embedding response did not include an embedding")

        data = sorted(data, key=lambda item: item.get("index", 0))
        usage = payload.get("usage") or {}
        cost = _extract_openrouter_cost(payload)
        self.last_usage = EmbeddingUsage(
            provider="openrouter",
            model=self.model_name,
            input_count=len(texts),
            prompt_tokens=usage.get("prompt_tokens"),
            total_tokens=usage.get("total_tokens"),
            cost=cost,
        )
        logger.info(
            "event=embedding_finished provider=openrouter model=%s input_count=%s returned_count=%s prompt_tokens=%s total_tokens=%s cost=%s elapsed_ms=%.2f",
            self.model_name,
            len(texts),
            len(data),
            self.last_usage.prompt_tokens,
            self.last_usage.total_tokens,
            self.last_usage.cost,
            _elapsed_ms(started_at),
        )
        return [self._validate_dimension([float(value) for value in item["embedding"]]) for item in data]

    def _deepinfra_embeddings(self, texts: list[str]) -> list[list[float]]:
        if not self.deepinfra_api_key:
            logger.error("event=embedding_failed provider=deepinfra model=%s reason=missing_api_key", self.model_name)
            raise RuntimeError("DEEPINFRA_API_KEY is required for DeepInfra embeddings")

        started_at = perf_counter()
        try:
            response = self._client.post(
                DEEPINFRA_EMBEDDINGS_URL,
                headers={
                    "Authorization": f"Bearer {self.deepinfra_api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "model": self.model_name,
                    "input": texts,
                    "encoding_format": "float",
                },
            )
            response.raise_for_status()
        except httpx.TimeoutException as exc:
            logger.exception(
                "event=embedding_failed provider=deepinfra model=%s input_count=%s reason=timeout elapsed_ms=%.2f",
                self.model_name,
                len(texts),
                _elapsed_ms(started_at),
            )
            raise RuntimeError("Embedding provider timed out") from exc
        except httpx.HTTPError as exc:
            status_code = exc.response.status_code if isinstance(exc, httpx.HTTPStatusError) else None
            logger.exception(
                "event=embedding_failed provider=deepinfra model=%s input_count=%s status_code=%s elapsed_ms=%.2f",
                self.model_name,
                len(texts),
                status_code,
                _elapsed_ms(started_at),
            )
            raise RuntimeError("Embedding provider request failed") from exc

        payload = response.json()
        data = payload.get("data") or []
        if len(data) != len(texts):
            logger.error(
                "event=embedding_failed provider=deepinfra model=%s input_count=%s returned_count=%s reason=count_mismatch elapsed_ms=%.2f",
                self.model_name,
                len(texts),
                len(data),
                _elapsed_ms(started_at),
            )
            raise RuntimeError(f"DeepInfra returned {len(data)} embeddings for {len(texts)} inputs")
        if any("embedding" not in item for item in data):
            logger.error(
                "event=embedding_failed provider=deepinfra model=%s input_count=%s reason=missing_embedding elapsed_ms=%.2f",
                self.model_name,
                len(texts),
                _elapsed_ms(started_at),
            )
            raise RuntimeError("DeepInfra embedding response did not include an embedding")

        data = sorted(data, key=lambda item: item.get("index", 0))
        usage = payload.get("usage") or {}
        cost = _extract_deepinfra_cost(payload)
        self.last_usage = EmbeddingUsage(
            provider="deepinfra",
            model=self.model_name,
            input_count=len(texts),
            prompt_tokens=usage.get("prompt_tokens"),
            total_tokens=usage.get("total_tokens"),
            cost=cost,
        )
        logger.info(
            "event=embedding_finished provider=deepinfra model=%s input_count=%s returned_count=%s prompt_tokens=%s total_tokens=%s cost=%s elapsed_ms=%.2f",
            self.model_name,
            len(texts),
            len(data),
            self.last_usage.prompt_tokens,
            self.last_usage.total_tokens,
            self.last_usage.cost,
            _elapsed_ms(started_at),
        )
        return [self._validate_dimension([float(value) for value in item["embedding"]]) for item in data]

    def _fake_embedding(self, text: str) -> list[float]:
        values: list[float] = []
        counter = 0
        while len(values) < self.dimension:
            digest = hashlib.sha256(f"{text}:{counter}".encode("utf-8")).digest()
            values.extend((byte / 127.5) - 1.0 for byte in digest)
            counter += 1
        values = values[: self.dimension]
        norm = math.sqrt(sum(value * value for value in values)) or 1.0
        return [value / norm for value in values]

    def _validate_dimension(self, vector: list[float]) -> list[float]:
        if len(vector) != self.dimension:
            raise RuntimeError(
                f"Embedding dimension mismatch: expected {self.dimension}, got {len(vector)}"
            )
        return vector


@lru_cache
def get_embedding_service() -> EmbeddingService:
    return EmbeddingService(
        settings.embedding_provider,
        settings.embedding_model_name,
        settings.embedding_dim,
        settings.openrouter_api_key,
        settings.deepinfra_api_key,
    )


def _elapsed_ms(started_at: float) -> float:
    return (perf_counter() - started_at) * 1000


def _extract_deepinfra_cost(payload: dict) -> float | None:
    inference_status = payload.get("inference_status") or {}
    return _float_or_none(inference_status.get("cost") or payload.get("cost"))


def _extract_openrouter_cost(payload: dict) -> float | None:
    usage = payload.get("usage") or {}
    return _float_or_none(usage.get("cost") or payload.get("cost"))


def _float_or_none(value) -> float | None:
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
