"""Embedding adapter for any API that follows the OpenAI embeddings format.

Works with DeepInfra (https://api.deepinfra.com/v1/openai), OpenRouter and
others: only the base URL, API key and model name change, all from settings.
Implements `backend.business.embeddings.TextEmbedder`.

Vectors are returned at the model's own size and checked against the size of
the database column; cosine similarity does not need them normalized.
"""

from collections.abc import Sequence
import logging
import math
from time import perf_counter

import httpx

logger = logging.getLogger(__name__)


class OpenAICompatibleEmbedder:
    def __init__(
        self,
        base_url: str,
        api_key: str,
        model: str,
        *,
        dimension: int,
        batch_size: int = 64,
        timeout_seconds: float = 60.0,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.url = f"{base_url.rstrip('/')}/embeddings"
        self.api_key = api_key
        self.model = model
        self.dimension = dimension
        self.batch_size = max(batch_size, 1)
        self._client = httpx.Client(timeout=timeout_seconds, transport=transport)

    def embed_texts(self, texts: Sequence[str]) -> list[list[float]]:
        vectors: list[list[float]] = []
        for start in range(0, len(texts), self.batch_size):
            vectors.extend(self._embed_batch(list(texts[start : start + self.batch_size])))
        return vectors

    def _embed_batch(self, texts: list[str]) -> list[list[float]]:
        started_at = perf_counter()
        try:
            response = self._client.post(
                self.url,
                headers={"Authorization": f"Bearer {self.api_key}"},
                json={"model": self.model, "input": texts, "encoding_format": "float"},
            )
            response.raise_for_status()
            payload = response.json()
            data = sorted(payload["data"], key=lambda item: item["index"])
            vectors = [[float(value) for value in item["embedding"]] for item in data]
        except (httpx.HTTPError, ValueError, KeyError, TypeError) as exc:
            logger.exception(
                "event=embedding_failed model=%s inputs=%s elapsed_ms=%.2f", self.model, len(texts), _elapsed_ms(started_at)
            )
            raise RuntimeError(f"Embedding request failed: {exc}") from exc

        if len(vectors) != len(texts):
            raise RuntimeError(f"Embedding API returned {len(vectors)} vectors for {len(texts)} inputs")
        for vector in vectors:
            if len(vector) != self.dimension:
                raise RuntimeError(f"Embedding dimension mismatch: expected {self.dimension}, got {len(vector)}")
            if not all(math.isfinite(value) for value in vector):
                raise RuntimeError("Embedding API returned a non-finite value")

        usage = payload.get("usage") or {}
        logger.info(
            "event=embedding_finished model=%s inputs=%s prompt_tokens=%s elapsed_ms=%.2f",
            self.model,
            len(texts),
            usage.get("prompt_tokens"),
            _elapsed_ms(started_at),
        )
        return vectors


def _elapsed_ms(started_at: float) -> float:
    return (perf_counter() - started_at) * 1000
