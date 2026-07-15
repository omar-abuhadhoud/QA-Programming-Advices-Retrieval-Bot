import httpx
import pytest

from app.services.embeddings import EmbeddingService


class FakeDeepInfraResponse:
    def raise_for_status(self) -> None:
        return None

    def json(self) -> dict:
        return {
            "data": [
                {"index": 1, "embedding": [0.0, 1.0]},
                {"index": 0, "embedding": [1.0, 0.0]},
            ],
            "usage": {"prompt_tokens": 8, "total_tokens": 8},
            "inference_status": {"cost": 0.00008},
        }


class FakeDeepInfraClient:
    def __init__(self) -> None:
        self.payload = None

    def post(self, *args, **kwargs) -> FakeDeepInfraResponse:
        self.payload = kwargs["json"]
        return FakeDeepInfraResponse()


class FakeOpenRouterResponse:
    def raise_for_status(self) -> None:
        return None

    def json(self) -> dict:
        return {
            "data": [
                {"index": 0, "embedding": [1.0, 0.0]},
                {"index": 1, "embedding": [0.0, 1.0]},
            ],
            "usage": {"prompt_tokens": 8, "total_tokens": 8, "cost": 0.00009},
        }


class FakeOpenRouterClient:
    def __init__(self) -> None:
        self.payload = None

    def post(self, *args, **kwargs) -> FakeOpenRouterResponse:
        self.payload = kwargs["json"]
        return FakeOpenRouterResponse()


def test_fake_embedding_is_deterministic_and_normalized() -> None:
    service = EmbeddingService(provider="fake", model_name="unused", dimension=8)

    first = service.embed_query("dependency injection")
    second = service.embed_query("dependency injection")

    assert first == second
    assert len(first) == 8


def test_deepinfra_embedding_uses_openai_compatible_payload() -> None:
    service = EmbeddingService(
        provider="deepinfra",
        model_name="Qwen/Qwen3-Embedding-8B",
        dimension=2,
        deepinfra_api_key="test-key",
    )
    fake_client = FakeDeepInfraClient()
    service._client = fake_client

    embeddings = service.embed_queries(["first", "second"])

    assert embeddings == [[1.0, 0.0], [0.0, 1.0]]
    assert service.last_usage is not None
    assert service.last_usage.cost == 0.00008
    assert service.last_usage.total_tokens == 8
    assert fake_client.payload == {
        "model": "Qwen/Qwen3-Embedding-8B",
        "input": ["first", "second"],
        "encoding_format": "float",
    }


def test_deepinfra_embedding_requires_api_key() -> None:
    service = EmbeddingService(
        provider="deepinfra",
        model_name="Qwen/Qwen3-Embedding-8B",
        dimension=2,
        deepinfra_api_key="",
    )

    with pytest.raises(RuntimeError, match="DEEPINFRA_API_KEY"):
        service.embed_query("dependency injection")


def test_deepinfra_embedding_timeout_raises_runtime_error(monkeypatch) -> None:
    service = EmbeddingService(
        provider="deepinfra",
        model_name="Qwen/Qwen3-Embedding-8B",
        dimension=2,
        deepinfra_api_key="test-key",
    )

    def raise_timeout(*_args, **_kwargs):
        raise httpx.ReadTimeout("timed out")

    monkeypatch.setattr(service._client, "post", raise_timeout)

    with pytest.raises(RuntimeError, match="timed out"):
        service.embed_query("dependency injection")


def test_openrouter_embedding_uses_openrouter_payload() -> None:
    service = EmbeddingService(
        provider="openrouter",
        model_name="qwen/qwen3-embedding-8b",
        dimension=2,
        openrouter_api_key="test-key",
    )
    fake_client = FakeOpenRouterClient()
    service._client = fake_client

    embeddings = service.embed_queries(["first", "second"])

    assert embeddings == [[1.0, 0.0], [0.0, 1.0]]
    assert service.last_usage is not None
    assert service.last_usage.cost == 0.00009
    assert service.last_usage.total_tokens == 8
    assert fake_client.payload == {
        "model": "qwen/qwen3-embedding-8b",
        "input": ["first", "second"],
    }


def test_openrouter_embedding_requires_api_key() -> None:
    service = EmbeddingService(
        provider="openrouter",
        model_name="qwen/qwen3-embedding-8b",
        dimension=2,
        openrouter_api_key="",
    )

    with pytest.raises(RuntimeError, match="OPENROUTER_API_KEY"):
        service.embed_query("dependency injection")


def test_openrouter_embedding_timeout_raises_runtime_error(monkeypatch) -> None:
    service = EmbeddingService(
        provider="openrouter",
        model_name="qwen/qwen3-embedding-8b",
        dimension=2,
        openrouter_api_key="test-key",
    )

    def raise_timeout(*_args, **_kwargs):
        raise httpx.ReadTimeout("timed out")

    monkeypatch.setattr(service._client, "post", raise_timeout)

    with pytest.raises(RuntimeError, match="timed out"):
        service.embed_query("dependency injection")
