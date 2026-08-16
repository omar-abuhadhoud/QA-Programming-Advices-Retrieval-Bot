import logging
import math
import time
from dataclasses import dataclass
from functools import lru_cache
from time import perf_counter
from typing import Any

import httpx

from app.core.config import settings
from app.core.embedding_contract import EMBEDDING_CONTRACT, EmbeddingContract
from app.services.text import normalize_text

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class EmbeddingUsage:
    provider: str
    model: str
    input_count: int
    prompt_tokens: int | None = None
    total_tokens: int | None = None
    cost: float | None = 0.0


class EmbeddingService:
    """Canonical symmetric question embedding client.

    Every saved question and incoming question goes through ``embed_questions``.
    Multiple inputs are sent to TEI in bounded batches. Single-question retrieval
    continues through the same request and validation path.
    """

    def __init__(
        self,
        base_url: str,
        *,
        contract: EmbeddingContract = EMBEDDING_CONTRACT,
        connect_timeout_seconds: float = 5.0,
        request_timeout_seconds: float = 60.0,
        retry_attempts: int = 3,
        client: httpx.Client | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.contract = contract
        self.retry_attempts = max(retry_attempts, 1)
        self._client = client or httpx.Client(
            timeout=httpx.Timeout(
                request_timeout_seconds,
                connect=connect_timeout_seconds,
            )
        )
        self.last_usage: EmbeddingUsage | None = None

    def prepare_question(self, text: str) -> str:
        prepared = normalize_text(text)
        if not prepared:
            raise RuntimeError("Question is empty after canonical normalization")
        return prepared

    def embed_question(self, text: str) -> list[float]:
        return self.embed_questions([text])[0]

    def embed_questions(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            self.last_usage = EmbeddingUsage(
                provider="tei",
                model=self.contract.model_id,
                input_count=0,
            )
            return []

        started_at = perf_counter()
        prepared = [self.prepare_question(text) for text in texts]
        batch_size = self.contract.max_client_batch_size
        if batch_size < 1:
            raise RuntimeError("Embedding batch size must be at least 1")

        embeddings: list[list[float]] = []
        request_count = 0
        for start in range(0, len(prepared), batch_size):
            embeddings.extend(self._embed_prepared_batch(prepared[start : start + batch_size]))
            request_count += 1
        self.last_usage = EmbeddingUsage(
            provider="tei",
            model=self.contract.model_id,
            input_count=len(texts),
        )
        logger.info(
            "event=embedding_finished provider=tei model=%s model_revision=%s "
            "fingerprint=%s input_count=%s request_count=%s batch_size_limit=%s elapsed_ms=%.2f",
            self.contract.model_id,
            self.contract.model_revision,
            self.contract.fingerprint,
            len(texts),
            request_count,
            batch_size,
            _elapsed_ms(started_at),
        )
        return embeddings

    def verify_server(self) -> dict[str, Any]:
        try:
            response = self._request("GET", "/info")
            payload = response.json()
        except (ValueError, httpx.HTTPError) as exc:
            raise RuntimeError("Could not read TEI server metadata") from exc

        expected = {
            "model_id": self.contract.model_id,
            "model_sha": self.contract.model_revision,
            "model_dtype": self.contract.dtype,
            "max_input_length": self.contract.max_input_length,
            "max_batch_tokens": self.contract.max_batch_tokens,
            "max_client_batch_size": self.contract.max_client_batch_size,
            "max_concurrent_requests": self.contract.max_concurrent_requests,
            "max_batch_requests": self.contract.effective_max_batch_requests,
            "tokenization_workers": self.contract.tokenization_workers,
            "auto_truncate": self.contract.server_auto_truncate,
            "version": self.contract.tei_version,
            "sha": self.contract.tei_git_sha,
        }
        mismatches = [
            f"{key}: expected {expected_value!r}, got {payload.get(key)!r}"
            for key, expected_value in expected.items()
            if payload.get(key) != expected_value
        ]
        pooling = ((payload.get("model_type") or {}).get("embedding") or {}).get("pooling")
        if pooling != self.contract.pooling:
            mismatches.append(
                f"pooling: expected {self.contract.pooling!r}, got {pooling!r}"
            )
        if mismatches:
            raise RuntimeError("Incompatible TEI embedding configuration: " + "; ".join(mismatches))
        return payload

    def _embed_prepared_batch(self, prepared: list[str]) -> list[list[float]]:
        payload = {
            "inputs": prepared,
            "truncate": self.contract.truncate,
            "truncation_direction": self.contract.truncation_direction,
            "prompt_name": None,
            "normalize": self.contract.normalize,
            "dimensions": self.contract.dimension,
        }
        started_at = perf_counter()
        try:
            response = self._request("POST", "/embed", json=payload)
            data = response.json()
        except (ValueError, httpx.HTTPError) as exc:
            logger.exception(
                "event=embedding_failed provider=tei model=%s reason=request_failed elapsed_ms=%.2f",
                self.contract.model_id,
                _elapsed_ms(started_at),
            )
            raise RuntimeError("TEI embedding request failed") from exc

        if (
            not isinstance(data, list)
            or len(data) != len(prepared)
            or any(not isinstance(vector, list) for vector in data)
        ):
            raise RuntimeError("TEI returned an invalid batch embedding response")
        return [
            self._validate_embedding([float(value) for value in vector])
            for vector in data
        ]

    def _request(self, method: str, path: str, **kwargs) -> httpx.Response:
        last_error: httpx.HTTPError | None = None
        for attempt in range(self.retry_attempts):
            try:
                response = self._client.request(method, f"{self.base_url}{path}", **kwargs)
                response.raise_for_status()
                return response
            except (httpx.TimeoutException, httpx.NetworkError, httpx.RemoteProtocolError) as exc:
                last_error = exc
            except httpx.HTTPStatusError as exc:
                if exc.response.status_code not in {429, 502, 503, 504}:
                    raise
                last_error = exc

            if attempt + 1 < self.retry_attempts:
                time.sleep(min(0.25 * (2**attempt), 1.0))

        assert last_error is not None
        raise last_error

    def _validate_embedding(self, vector: list[float]) -> list[float]:
        if len(vector) != self.contract.dimension:
            raise RuntimeError(
                f"Embedding dimension mismatch: expected {self.contract.dimension}, got {len(vector)}"
            )
        if not all(math.isfinite(value) for value in vector):
            raise RuntimeError("TEI returned a non-finite embedding value")
        norm = math.sqrt(sum(value * value for value in vector))
        if self.contract.normalize and not math.isclose(norm, 1.0, rel_tol=1e-4, abs_tol=1e-4):
            raise RuntimeError(f"TEI returned a non-normalized embedding (L2 norm {norm:.8f})")
        return vector


@lru_cache
def get_embedding_service() -> EmbeddingService:
    return EmbeddingService(
        settings.tei_base_url,
        connect_timeout_seconds=settings.tei_connect_timeout_seconds,
        request_timeout_seconds=settings.tei_request_timeout_seconds,
        retry_attempts=settings.tei_retry_attempts,
    )


def _elapsed_ms(started_at: float) -> float:
    return (perf_counter() - started_at) * 1000
