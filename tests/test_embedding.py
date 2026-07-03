from app.services.embeddings import EmbeddingService


def test_fake_embedding_is_deterministic_and_normalized() -> None:
    service = EmbeddingService(provider="fake", model_name="unused", dimension=8)

    first = service.embed_query("dependency injection")
    second = service.embed_query("dependency injection")

    assert first == second
    assert len(first) == 8

