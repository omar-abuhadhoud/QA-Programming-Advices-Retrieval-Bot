import math
from dataclasses import replace

import httpx
import pytest

from backend.core.embedding_contract import EMBEDDING_CONTRACT
from backend.business.embeddings import EmbeddingService


class FakeClient:
    def __init__(self, responses: list[httpx.Response]) -> None:
        self.responses = responses
        self.requests: list[tuple[str, str, dict]] = []

    def request(self, method: str, url: str, **kwargs) -> httpx.Response:
        self.requests.append((method, url, kwargs))
        return self.responses.pop(0)


def response(status: int, payload, path: str = "/v1/embeddings") -> httpx.Response:
    return httpx.Response(
        status,
        json=payload,
        request=httpx.Request("GET" if path == "/info" else "POST", f"http://tei{path}"),
    )


def embedding_payload(
    vectors: list[list[float]],
    *,
    prompt_tokens: int = 0,
    total_tokens: int = 0,
) -> dict:
    return {
        "object": "list",
        "data": [
            {"object": "embedding", "embedding": vector, "index": index}
            for index, vector in enumerate(vectors)
        ],
        "model": EMBEDDING_CONTRACT.model_id,
        "usage": {"prompt_tokens": prompt_tokens, "total_tokens": total_tokens},
    }


def small_contract():
    return replace(EMBEDDING_CONTRACT, dimension=2)


def test_canonical_payload_is_explicit_and_batches_questions() -> None:
    client = FakeClient(
        [response(200, embedding_payload([[1.0, 0.0], [0.0, 1.0]], prompt_tokens=5, total_tokens=5))]
    )
    service = EmbeddingService("http://tei", contract=small_contract(), client=client)

    embeddings = service.embed_questions(["  Reset PASSWORD?! ", "Weather today"])

    assert embeddings == [[1.0, 0.0], [0.0, 1.0]]
    assert [request[2]["json"] for request in client.requests] == [
        {
            "input": ["reset password", "weather today"],
            "model": EMBEDDING_CONTRACT.model_id,
            "encoding_format": "float",
            "dimensions": 2,
        },
    ]
    assert client.requests[0][1] == "http://tei/v1/embeddings"
    assert service.last_usage is not None
    assert service.last_usage.provider == "tei"
    assert service.last_usage.model == EMBEDDING_CONTRACT.model_id
    assert service.last_usage.prompt_tokens == 5
    assert service.last_usage.total_tokens == 5


def test_inputs_are_chunked_at_the_client_batch_limit() -> None:
    contract = replace(small_contract(), max_client_batch_size=2)
    client = FakeClient(
        [
            response(200, embedding_payload([[1.0, 0.0], [0.0, 1.0]], prompt_tokens=2, total_tokens=2)),
            response(200, embedding_payload([[1.0, 0.0]], prompt_tokens=1, total_tokens=1)),
        ]
    )
    service = EmbeddingService("http://tei", contract=contract, client=client)

    embeddings = service.embed_questions(["one", "two", "three"])

    assert embeddings == [[1.0, 0.0], [0.0, 1.0], [1.0, 0.0]]
    assert [request[2]["json"]["input"] for request in client.requests] == [
        ["one", "two"],
        ["three"],
    ]
    assert service.last_usage is not None
    assert service.last_usage.prompt_tokens == 3
    assert service.last_usage.total_tokens == 3


def test_batch_response_cardinality_mismatch_is_rejected() -> None:
    service = EmbeddingService(
        "http://tei",
        contract=small_contract(),
        client=FakeClient([response(200, embedding_payload([[1.0, 0.0]]))]),
    )

    with pytest.raises(RuntimeError, match="invalid batch embedding response"):
        service.embed_questions(["one", "two"])


def test_same_input_through_same_path_returns_equivalent_normalized_vectors() -> None:
    vector = [math.sqrt(0.5), math.sqrt(0.5)]
    client = FakeClient(
        [response(200, embedding_payload([vector])), response(200, embedding_payload([vector]))]
    )
    service = EmbeddingService("http://tei", contract=small_contract(), client=client)

    first = service.embed_question("How can I reset my password?")
    second = service.embed_question("How can I reset my password?")

    assert first == pytest.approx(second, rel=1e-7, abs=1e-7)
    assert math.sqrt(sum(value * value for value in first)) == pytest.approx(1.0, abs=1e-6)


def test_dimension_mismatch_is_rejected() -> None:
    service = EmbeddingService(
        "http://tei",
        contract=small_contract(),
        client=FakeClient([response(200, embedding_payload([[1.0, 0.0, 0.0]]))]),
    )

    with pytest.raises(RuntimeError, match="dimension mismatch"):
        service.embed_question("question")


def test_non_normalized_vector_is_rejected() -> None:
    service = EmbeddingService(
        "http://tei",
        contract=small_contract(),
        client=FakeClient([response(200, embedding_payload([[1.0, 1.0]]))]),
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
        "max_batch_tokens": EMBEDDING_CONTRACT.max_batch_tokens,
        "max_client_batch_size": EMBEDDING_CONTRACT.max_client_batch_size,
        "max_concurrent_requests": EMBEDDING_CONTRACT.max_concurrent_requests,
        "max_batch_requests": EMBEDDING_CONTRACT.effective_max_batch_requests,
        "tokenization_workers": EMBEDDING_CONTRACT.tokenization_workers,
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


def test_runtime_only_server_changes_are_accepted() -> None:
    info = compatible_info()
    info.update(
        model_dtype="float16",
        max_input_length=32768,
        max_batch_tokens=4096,
        max_client_batch_size=64,
        max_concurrent_requests=128,
        max_batch_requests=32,
        tokenization_workers=8,
        auto_truncate=False,
        version="future-tei-version",
        sha="future-tei-sha",
    )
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


def test_v1_route_requires_server_auto_truncation_to_be_disabled() -> None:
    info = compatible_info()
    info["auto_truncate"] = True
    service = EmbeddingService(
        "http://tei",
        client=FakeClient([response(200, info, path="/info")]),
    )

    with pytest.raises(RuntimeError, match="auto_truncate"):
        service.verify_server()


def test_embedding_contract_has_resolved_native_values() -> None:
    assert EMBEDDING_CONTRACT.dimension == 1024
    assert EMBEDDING_CONTRACT.pooling == "last_token"
    assert EMBEDDING_CONTRACT.normalize is True
    assert EMBEDDING_CONTRACT.instruction is None
    assert EMBEDDING_CONTRACT.similarity_metric == "cosine"
    assert EMBEDDING_CONTRACT.dtype == "float16"
    assert EMBEDDING_CONTRACT.accelerator == "cuda"
    assert EMBEDDING_CONTRACT.max_batch_tokens == 32768
    assert EMBEDDING_CONTRACT.max_client_batch_size == 128
    assert EMBEDDING_CONTRACT.max_concurrent_requests == 512
    assert EMBEDDING_CONTRACT.requested_max_batch_requests == 128
    assert EMBEDDING_CONTRACT.tokenization_workers == 16
    assert EMBEDDING_CONTRACT.fingerprint == (
        "444447b4facf86daef800a6b757018baaf5f206e8b3a0823fc2d0910b2c39280"
    )


def test_runtime_changes_do_not_change_semantic_fingerprint() -> None:
    runtime_changed = replace(
        EMBEDDING_CONTRACT,
        tei_version="future-tei-version",
        tei_git_sha="future-tei-sha",
        tei_image="gpu-image",
        tei_image_digest="gpu-digest",
        dtype="float16",
        max_client_batch_size=64,
        max_concurrent_requests=128,
        max_input_length=32768,
        max_batch_tokens=8192,
        truncate=True,
        truncation_direction="left",
        tokenization_workers=8,
    )

    assert runtime_changed.fingerprint == EMBEDDING_CONTRACT.fingerprint
    assert runtime_changed.runtime_fingerprint != EMBEDDING_CONTRACT.runtime_fingerprint


def test_semantic_changes_change_semantic_fingerprint() -> None:
    semantic_changed = replace(EMBEDDING_CONTRACT, model_revision="different-model-revision")

    assert semantic_changed.fingerprint != EMBEDDING_CONTRACT.fingerprint
