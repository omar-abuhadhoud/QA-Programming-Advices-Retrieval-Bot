import pytest

from backend.business import retrieval
from backend.business.embeddings import canonical_question, embed_records
from backend.data_access.models import QuestionInterval
from backend.core.embedding_contract import STORED_EMBEDDING_DIMENSION


class RecordingEmbedder:
    """Any object with embed_texts(texts) is an embedder: the business code knows nothing else."""

    def __init__(self) -> None:
        self.calls: list[list[str]] = []

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        self.calls.append(list(texts))
        return [[1.0] * STORED_EMBEDDING_DIMENSION for _ in texts]


def test_record_is_embedded_as_question_then_answer_and_query_in_the_same_canonical_form(monkeypatch) -> None:
    embedder = RecordingEmbedder()
    monkeypatch.setattr(retrieval, "embedding_search", lambda *_args: [])

    record = QuestionInterval(
        question_original="  How can I reset my PASSWORD?! ",
        answer_transcript="umm so you open the the settings",
        answer_refined="Open settings, then Security.",
        refinement_status="completed",
        start_seconds=1,
    )
    embed_records([record], embedder, batch_size=8)
    retrieval.retrieve_intervals(object(), "How can I reset my password?", 3, embedder)

    assert embedder.calls == [
        ["question: how can i reset my password\nanswer: open settings then security."],
        ["how can i reset my password"],
    ]
    assert record.embedding is not None


def test_only_the_original_question_with_the_refined_answer_is_embedded() -> None:
    embedder = RecordingEmbedder()
    records = [
        QuestionInterval(question_original="q1", answer_transcript="raw", answer_refined="a1", refinement_status="completed"),
        QuestionInterval(question_original="q2", answer_transcript="raw", refinement_status="pending"),
        QuestionInterval(question_original="q3", answer_transcript="raw", refinement_status="failed"),
        QuestionInterval(question_original="q4", answer_transcript=None, refinement_status="pending"),
        QuestionInterval(question_original="", answer_refined="a5", refinement_status="completed"),
    ]

    done = embed_records(records, embedder, batch_size=8)

    assert done == 1
    assert embedder.calls == [["question: q1\nanswer: a1"]]
    assert [record.embedding is not None for record in records] == [True, False, False, False, False]


def test_empty_question_is_rejected_before_reaching_the_embedder() -> None:
    with pytest.raises(RuntimeError, match="empty"):
        canonical_question(" ?! ")


def test_openai_compatible_embedder_returns_vectors_in_input_order_and_checks_their_size():
    import json

    import httpx

    from backend.integrations.embeddings.openai_compatible import OpenAICompatibleEmbedder

    requests = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        requests.append(body)
        data = [{"index": i, "embedding": [float(i)] * 3} for i in range(len(body["input"]))][::-1]
        return httpx.Response(200, json={"data": data, "usage": {"prompt_tokens": 5}})

    embedder = OpenAICompatibleEmbedder(
        "https://emb.test/v1", "k", "Qwen/Qwen3-Embedding-8B", dimension=3, batch_size=2,
        transport=httpx.MockTransport(handler),
    )

    vectors = embedder.embed_texts(["a", "b", "c"])

    assert vectors == [[0.0] * 3, [1.0] * 3, [0.0] * 3]
    assert [r["input"] for r in requests] == [["a", "b"], ["c"]]
    assert requests[0]["model"] == "Qwen/Qwen3-Embedding-8B"

    wrong_size = OpenAICompatibleEmbedder("https://emb.test/v1", "k", "m", dimension=4, transport=httpx.MockTransport(handler))
    with pytest.raises(RuntimeError, match="dimension mismatch"):
        wrong_size.embed_texts(["a"])
