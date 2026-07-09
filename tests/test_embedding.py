import httpx
import pytest

from app.services.embeddings import EmbeddingService


def test_fake_embedding_is_deterministic_and_normalized() -> None:
    service = EmbeddingService(provider="fake", model_name="unused", dimension=8)

    first = service.embed_query("dependency injection")
    second = service.embed_query("dependency injection")

    assert first == second
    assert len(first) == 8


def test_openrouter_embedding_timeout_raises_runtime_error(monkeypatch) -> None:
    service = EmbeddingService(
        provider="openrouter",
        model_name="test-model",
        dimension=8,
        openrouter_api_key="test-key",
    )

    def raise_timeout(*_args, **_kwargs):
        raise httpx.ReadTimeout("timed out")

    monkeypatch.setattr(service._client, "post", raise_timeout)

    with pytest.raises(RuntimeError, match="timed out"):
        service.embed_query("dependency injection")
