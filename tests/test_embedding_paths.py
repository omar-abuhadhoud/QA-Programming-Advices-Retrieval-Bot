from backend.core.embedding_contract import EMBEDDING_CONTRACT
from backend.business import ingestion, retrieval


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
