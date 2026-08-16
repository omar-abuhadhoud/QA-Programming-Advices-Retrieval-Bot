from types import SimpleNamespace

import pytest

from app.core.embedding_contract import EMBEDDING_CONTRACT
from app.services import ingestion, retrieval
from app.services.embedding_registry import assert_embedding_configuration


def stored_contract(**overrides):
    values = {
        "fingerprint": EMBEDDING_CONTRACT.fingerprint,
        "model_id": EMBEDDING_CONTRACT.model_id,
        "model_revision": EMBEDDING_CONTRACT.model_revision,
        "tei_version": EMBEDDING_CONTRACT.tei_version,
        "tei_image_digest": EMBEDDING_CONTRACT.tei_image_digest,
        "dimension": EMBEDDING_CONTRACT.dimension,
        "normalize": EMBEDDING_CONTRACT.normalize,
        "pooling": EMBEDDING_CONTRACT.pooling,
        "dtype": EMBEDDING_CONTRACT.dtype,
        "max_input_length": EMBEDDING_CONTRACT.max_input_length,
        "truncate": EMBEDDING_CONTRACT.truncate,
        "server_auto_truncate": EMBEDDING_CONTRACT.server_auto_truncate,
        "instruction": EMBEDDING_CONTRACT.instruction,
        "preprocessing_version": EMBEDDING_CONTRACT.preprocessing_version,
        "similarity_metric": EMBEDDING_CONTRACT.similarity_metric,
        "max_batch_tokens": EMBEDDING_CONTRACT.max_batch_tokens,
        "max_client_batch_size": EMBEDDING_CONTRACT.max_client_batch_size,
        "max_concurrent_requests": EMBEDDING_CONTRACT.max_concurrent_requests,
        "requested_max_batch_requests": EMBEDDING_CONTRACT.requested_max_batch_requests,
        "effective_max_batch_requests": EMBEDDING_CONTRACT.effective_max_batch_requests,
        "rayon_num_threads": EMBEDDING_CONTRACT.rayon_num_threads,
        "omp_num_threads": EMBEDDING_CONTRACT.omp_num_threads,
        "mkl_num_threads": EMBEDDING_CONTRACT.mkl_num_threads,
        "tokenization_workers": EMBEDDING_CONTRACT.tokenization_workers,
        "ready": True,
    }
    values.update(overrides)
    return SimpleNamespace(**values)


class RecordingEmbeddingService:
    def __init__(self) -> None:
        self.calls: list[list[str]] = []
        self.last_usage = None

    def embed_questions(self, questions: list[str]) -> list[list[float]]:
        self.calls.append(questions)
        return [[1.0] * EMBEDDING_CONTRACT.dimension for _ in questions]

    def embed_question(self, question: str) -> list[float]:
        self.calls.append([question])
        return [1.0] * EMBEDDING_CONTRACT.dimension


class FakeIngestionDb:
    def scalar(self, _query):
        return None

    def add(self, _value) -> None:
        return None

    def flush(self) -> None:
        return None

    def add_all(self, _values) -> None:
        return None


def test_ingestion_and_query_use_original_question_through_canonical_service(monkeypatch) -> None:
    service = RecordingEmbeddingService()
    monkeypatch.setattr(ingestion, "assert_embedding_configuration", lambda _db: None)
    monkeypatch.setattr(retrieval, "assert_embedding_configuration", lambda _db: None)
    monkeypatch.setattr(ingestion, "get_embedding_service", lambda: service)
    monkeypatch.setattr(retrieval, "get_embedding_service", lambda: service)
    monkeypatch.setattr(retrieval, "embedding_search", lambda *_args: [])

    ingestion._ingest_video_item(
        FakeIngestionDb(),
        {
            "id": "video-id",
            "snippet": {
                "title": "Video",
                "description": "00:01 How can I reset my password?",
            },
        },
        "https://www.youtube.com/watch?v=video-id",
    )
    retrieval.retrieve_intervals(object(), "How can I reset my password?", 3)

    assert service.calls == [
        ["How can I reset my password?"],
        ["How can I reset my password?"],
    ]


def test_stored_fingerprint_mismatch_is_rejected() -> None:
    class Db:
        def scalar(self, _query):
            return stored_contract(fingerprint="wrong")

    with pytest.raises(RuntimeError, match="incompatible"):
        assert_embedding_configuration(Db())


def test_runtime_metadata_mismatch_does_not_reject_stored_embeddings() -> None:
    class Db:
        def scalar(self, _query):
            return stored_contract(
                tei_version="different",
                tei_image_digest="different",
                dtype="float16",
                max_client_batch_size=1,
                max_concurrent_requests=1,
                rayon_num_threads=1,
                omp_num_threads=1,
                mkl_num_threads=1,
                tokenization_workers=1,
            )

    assert assert_embedding_configuration(Db()).ready is True


def test_not_ready_embedding_set_is_rejected() -> None:
    class Db:
        def scalar(self, _query):
            return stored_contract(ready=False)

    with pytest.raises(RuntimeError, match="not ready"):
        assert_embedding_configuration(Db())
