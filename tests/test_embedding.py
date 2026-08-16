import math
from dataclasses import replace

import httpx
import pytest

from app.core.embedding_contract import EMBEDDING_CONTRACT
from app.services.embeddings import EmbeddingService


class FakeClient:
    def __init__(self, responses: list[httpx.Response]) -> None:
        self.responses = responses
        self.requests: list[tuple[str, str, dict]] = []

    def request(self, method: str, url: str, **kwargs) -> httpx.Response:
        self.requests.append((method, url, kwargs))
        return self.responses.pop(0)


def response(status: int, payload, path: str = "/embed") -> httpx.Response:
    return httpx.Response(
        status,
        json=payload,
        request=httpx.Request("POST" if path == "/embed" else "GET", f"http://tei{path}"),
    )


def small_contract():
    return replace(EMBEDDING_CONTRACT, dimension=2)


def test_canonical_payload_is_explicit_and_one_question_per_request() -> None:
    client = FakeClient([response(200, [[1.0, 0.0]]), response(200, [[0.0, 1.0]])])
    service = EmbeddingService("http://tei", contract=small_contract(), client=client)

    embeddings = service.embed_questions(["  Reset PASSWORD?! ", "Weather today"])

    assert embeddings == [[1.0, 0.0], [0.0, 1.0]]
    assert [request[2]["json"] for request in client.requests] == [
        {
            "inputs": ["reset password"],
            "truncate": False,
            "truncation_direction": "right",
            "prompt_name": None,
            "normalize": True,
            "dimensions": 2,
        },
        {
            "inputs": ["weather today"],
            "truncate": False,
            "truncation_direction": "right",
            "prompt_name": None,
            "normalize": True,
            "dimensions": 2,
        },
    ]
    assert service.last_usage is not None
    assert service.last_usage.provider == "tei"
    assert service.last_usage.model == EMBEDDING_CONTRACT.model_id


def test_same_input_through_same_path_returns_equivalent_normalized_vectors() -> None:
    vector = [math.sqrt(0.5), math.sqrt(0.5)]
    client = FakeClient([response(200, [vector]), response(200, [vector])])
    service = EmbeddingService("http://tei", contract=small_contract(), client=client)

    first = service.embed_question("How can I reset my password?")
    second = service.embed_question("How can I reset my password?")

    assert first == pytest.approx(second, rel=1e-7, abs=1e-7)
    assert math.sqrt(sum(value * value for value in first)) == pytest.approx(1.0, abs=1e-6)


def test_dimension_mismatch_is_rejected() -> None:
    service = EmbeddingService(
        "http://tei",
        contract=small_contract(),
        client=FakeClient([response(200, [[1.0, 0.0, 0.0]])]),
    )

    with pytest.raises(RuntimeError, match="dimension mismatch"):
        service.embed_question("question")


def test_non_normalized_vector_is_rejected() -> None:
    service = EmbeddingService(
        "http://tei",
        contract=small_contract(),
        client=FakeClient([response(200, [[1.0, 1.0]])]),
    )

    with pytest.raises(RuntimeError, match="non-normalized"):
        service.embed_question("question")


def compatible_info() -> dict:
    return {
        "model_id": EMBEDDING_CONTRACT.model_id,
        "model_sha": EMBEDDING_CONTRACT.model_revision,
        "model_dtype": EMBEDDING_CONTRACT.dtype,
        "model_type": {"embedding": {"pooling": EMBEDDING_CONTRACT.pooling}},
        "max_input_length": EMBEDDING_CONTRACT.max_input_length,
        "max_client_batch_size": EMBEDDING_CONTRACT.max_client_batch_size,
        "max_concurrent_requests": EMBEDDING_CONTRACT.max_concurrent_requests,
        "max_batch_requests": EMBEDDING_CONTRACT.effective_max_batch_requests,
        "auto_truncate": EMBEDDING_CONTRACT.server_auto_truncate,
        "version": EMBEDDING_CONTRACT.tei_version,
        "sha": EMBEDDING_CONTRACT.tei_git_sha,
    }


def test_server_contract_is_verified() -> None:
    info = compatible_info()
    service = EmbeddingService(
        "http://tei",
        client=FakeClient([response(200, info, path="/info")]),
    )

    assert service.verify_server() == info


def test_incompatible_server_contract_is_rejected() -> None:
    info = compatible_info()
    info["model_sha"] = "floating-or-wrong-revision"
    service = EmbeddingService(
        "http://tei",
        client=FakeClient([response(200, info, path="/info")]),
    )

    with pytest.raises(RuntimeError, match="model_sha"):
        service.verify_server()


def test_embedding_contract_has_resolved_native_values() -> None:
    assert EMBEDDING_CONTRACT.dimension == 1024
    assert EMBEDDING_CONTRACT.pooling == "last_token"
    assert EMBEDDING_CONTRACT.normalize is True
    assert EMBEDDING_CONTRACT.instruction is None
    assert EMBEDDING_CONTRACT.similarity_metric == "cosine"
    assert EMBEDDING_CONTRACT.fingerprint == (
        "537d412d57c176a58eaa428e7b6932b7bd9921649f07e777dd08e48925f810a6"
    )
