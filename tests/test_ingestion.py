import logging

from app.services.ingestion import IngestedVideo, _log_ingestion_summary


def test_ingestion_summary_logs_embedding_cost(caplog) -> None:
    ingested = IngestedVideo(
        youtube_video_id="abc123",
        url="https://www.youtube.com/watch?v=abc123",
        title="Test video",
        intervals_imported=2,
        embedding_provider="deepinfra",
        embedding_model="Qwen/Qwen3-Embedding-8B",
        embedding_prompt_tokens=10,
        embedding_total_tokens=10,
        embedding_cost=0.0001,
    )

    with caplog.at_level(logging.INFO, logger="app.services.ingestion"):
        _log_ingestion_summary("ingest", ingested)

    message = caplog.records[0].getMessage()
    assert "embedding_provider=deepinfra" in message
    assert "embedding_model=Qwen/Qwen3-Embedding-8B" in message
    assert "embedding_total_tokens=10" in message
    assert "embedding_cost=0.0001" in message
