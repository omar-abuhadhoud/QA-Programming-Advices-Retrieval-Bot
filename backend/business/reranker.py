from dataclasses import dataclass
from functools import lru_cache
import logging
from time import perf_counter

import httpx

from backend.core.config import settings

DEEPINFRA_INFERENCE_URL = "https://api.deepinfra.com/v1/inference"
logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RerankScore:
    index: int
    score: float


class RerankerService:
    def __init__(
        self,
        provider: str,
        model_name: str,
        instruction: str,
        deepinfra_api_key: str = "",
    ) -> None:
        self.provider = provider
        self.model_name = model_name
        self.instruction = instruction
        self.deepinfra_api_key = deepinfra_api_key
        self._client = httpx.Client(timeout=60)

    def rerank(self, query: str, documents: list[str]) -> list[RerankScore]:
        if not documents:
            return []

        if self.provider == "deepinfra":
            return self._deepinfra_rerank(query, documents)

        if self.provider == "none":
            return [RerankScore(index=index, score=0.0) for index, _ in enumerate(documents)]

        raise RuntimeError(f"Unsupported reranker provider '{self.provider}'. Use 'deepinfra' or 'none'.")

    def _deepinfra_rerank(self, query: str, documents: list[str]) -> list[RerankScore]:
        if not self.deepinfra_api_key:
            logger.error("event=reranker_failed provider=deepinfra model=%s reason=missing_api_key", self.model_name)
            raise RuntimeError("DEEPINFRA_API_KEY is required for DeepInfra reranking")

        started_at = perf_counter()
        try:
            response = self._client.post(
                f"{DEEPINFRA_INFERENCE_URL}/{self.model_name}",
                headers={
                    "Authorization": f"bearer {self.deepinfra_api_key}",
                    "Content-Type": "application/json",
                },
                json={
                    "queries": [self._instruction_query(query)],
                    "documents": documents,
                },
            )
            response.raise_for_status()
        except httpx.TimeoutException as exc:
            logger.exception(
                "event=reranker_failed provider=deepinfra model=%s document_count=%s reason=timeout elapsed_ms=%.2f",
                self.model_name,
                len(documents),
                _elapsed_ms(started_at),
            )
            raise RuntimeError("Reranker provider timed out") from exc
        except httpx.HTTPError as exc:
            status_code = exc.response.status_code if isinstance(exc, httpx.HTTPStatusError) else None
            logger.exception(
                "event=reranker_failed provider=deepinfra model=%s document_count=%s status_code=%s elapsed_ms=%.2f",
                self.model_name,
                len(documents),
                status_code,
                _elapsed_ms(started_at),
            )
            raise RuntimeError("Reranker provider request failed") from exc

        payload = response.json()
        scores = payload.get("scores") or []
        if len(scores) != len(documents):
            logger.error(
                "event=reranker_failed provider=deepinfra model=%s document_count=%s returned_count=%s reason=count_mismatch elapsed_ms=%.2f",
                self.model_name,
                len(documents),
                len(scores),
                _elapsed_ms(started_at),
            )
            raise RuntimeError(f"DeepInfra returned {len(scores)} reranker scores for {len(documents)} documents")

        inference_status = payload.get("inference_status") or {}
        logger.info(
            "event=reranker_finished provider=deepinfra model=%s document_count=%s input_tokens=%s runtime_ms=%s cost=%s elapsed_ms=%.2f",
            self.model_name,
            len(documents),
            payload.get("input_tokens") or inference_status.get("tokens_input"),
            inference_status.get("runtime_ms"),
            inference_status.get("cost"),
            _elapsed_ms(started_at),
        )
        return [RerankScore(index=index, score=float(score)) for index, score in enumerate(scores)]

    def _instruction_query(self, query: str) -> str:
        if not self.instruction:
            return query
        return f"Instruct: {self.instruction}\nQuery: {query}"


@lru_cache
def get_reranker_service() -> RerankerService:
    return RerankerService(
        settings.reranker_provider,
        settings.reranker_model_name,
        settings.reranker_instruction,
        settings.deepinfra_api_key,
    )


def _elapsed_ms(started_at: float) -> float:
    return (perf_counter() - started_at) * 1000
