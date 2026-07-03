import hashlib
import math
from functools import lru_cache

import httpx

from app.core.config import settings

OPENROUTER_EMBEDDINGS_URL = "https://openrouter.ai/api/v1/embeddings"


class EmbeddingService:
    def __init__(self, provider: str, model_name: str, dimension: int, openrouter_api_key: str = "") -> None:
        self.provider = provider
        self.model_name = model_name
        self.dimension = dimension
        self.openrouter_api_key = openrouter_api_key
        self._client = httpx.Client(timeout=60)
        self._model = None

    def embed_query(self, text: str) -> list[float]:
        return self.embed_queries([text])[0]

    def embed_passage(self, text: str) -> list[float]:
        return self.embed_passages([text])[0]

    def embed_queries(self, texts: list[str]) -> list[list[float]]:
        return self._embed_many(texts, input_type="search_query")

    def embed_passages(self, texts: list[str]) -> list[list[float]]:
        return self._embed_many(texts, input_type="search_document")

    def _embed_many(self, texts: list[str], input_type: str) -> list[list[float]]:
        if not texts:
            return []

        if self.provider == "fake":
            return [self._fake_embedding(text) for text in texts]

        if self.provider == "openrouter":
            return self._openrouter_embeddings(texts, input_type)

        if self._model is None:
            from sentence_transformers import SentenceTransformer

            self._model = SentenceTransformer(self.model_name, trust_remote_code=True)

        prefix = "query" if input_type == "search_query" else "passage"
        vectors = self._model.encode([f"{prefix}: {text}" for text in texts], normalize_embeddings=True)
        return [self._validate_dimension([float(value) for value in vector.tolist()]) for vector in vectors]

    def _openrouter_embeddings(self, texts: list[str], input_type: str) -> list[list[float]]:
        if not self.openrouter_api_key:
            raise RuntimeError("OPENROUTER_API_KEY is required for OpenRouter embeddings")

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
        payload = response.json()
        data = payload.get("data") or []
        if len(data) != len(texts):
            raise RuntimeError(f"OpenRouter returned {len(data)} embeddings for {len(texts)} inputs")
        if any("embedding" not in item for item in data):
            raise RuntimeError("OpenRouter embedding response did not include an embedding")

        data = sorted(data, key=lambda item: item.get("index", 0))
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
    )
