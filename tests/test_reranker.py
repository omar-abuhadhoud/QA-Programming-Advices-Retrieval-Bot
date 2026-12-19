import httpx
import pytest

from backend.business.reranker import RerankerService


class FakeResponse:
    def raise_for_status(self) -> None:
        return None

    def json(self) -> dict:
        return {
            "scores": [0.9, 0.2],
            "input_tokens": 12,
            "inference_status": {"runtime_ms": 10, "cost": 0.001},
        }


class FakeClient:
    def __init__(self) -> None:
        self.payload = None

    def post(self, *args, **kwargs) -> FakeResponse:
        self.payload = kwargs["json"]
        return FakeResponse()


class FakeBadCountResponse:
    def raise_for_status(self) -> None:
        return None

    def json(self) -> dict:
        return {"scores": [0.9]}


class FakeBadCountClient:
    def post(self, *args, **kwargs) -> FakeBadCountResponse:
        return FakeBadCountResponse()


class FakeTimeoutClient:
    def post(self, *args, **kwargs) -> FakeResponse:
        raise httpx.ReadTimeout("timed out")


def test_deepinfra_reranker_returns_indexed_scores() -> None:
    service = RerankerService(
        provider="deepinfra",
        model_name="Qwen/Qwen3-Reranker-0.6B",
        instruction="retrieve relevant passages that are similar to the query",
        deepinfra_api_key="test-key",
    )
    fake_client = FakeClient()
    service._client = fake_client

    scores = service.rerank("dependency injection", ["doc one", "doc two"])

    assert [(score.index, score.score) for score in scores] == [(0, 0.9), (1, 0.2)]
    assert fake_client.payload == {
        "queries": ["Instruct: retrieve relevant passages that are similar to the query\nQuery: dependency injection"],
        "documents": ["doc one", "doc two"],
    }


def test_deepinfra_reranker_requires_api_key() -> None:
    service = RerankerService(
        provider="deepinfra",
        model_name="Qwen/Qwen3-Reranker-0.6B",
        instruction="",
        deepinfra_api_key="",
    )

    with pytest.raises(RuntimeError, match="DEEPINFRA_API_KEY"):
        service.rerank("dependency injection", ["doc one"])


def test_deepinfra_reranker_validates_score_count() -> None:
    service = RerankerService(
        provider="deepinfra",
        model_name="Qwen/Qwen3-Reranker-0.6B",
        instruction="",
        deepinfra_api_key="test-key",
    )
    service._client = FakeBadCountClient()

    with pytest.raises(RuntimeError, match="reranker scores"):
        service.rerank("dependency injection", ["doc one", "doc two"])


def test_deepinfra_reranker_wraps_timeouts() -> None:
    service = RerankerService(
        provider="deepinfra",
        model_name="Qwen/Qwen3-Reranker-0.6B",
        instruction="",
        deepinfra_api_key="test-key",
    )
    service._client = FakeTimeoutClient()

    with pytest.raises(RuntimeError, match="timed out"):
        service.rerank("dependency injection", ["doc one"])
