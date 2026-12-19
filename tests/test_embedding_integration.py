import math
import os

import pytest

from backend.business.embeddings import embed_question_text, embed_question_texts
from backend.integrations.embeddings import get_embedder, verify_embedder


pytestmark = pytest.mark.skipif(
    os.getenv("RUN_TEI_SMOKE_TEST") != "1",
    reason="set RUN_TEI_SMOKE_TEST=1 with the pinned TEI service running",
)


def cosine(left: list[float], right: list[float]) -> float:
    return sum(a * b for a, b in zip(left, right, strict=True)) / (
        math.sqrt(sum(value * value for value in left))
        * math.sqrt(sum(value * value for value in right))
    )


def test_live_qwen3_semantic_smoke_and_batch_shape_consistency() -> None:
    verify_embedder()
    service = get_embedder()
    first, paraphrase, unrelated = embed_question_texts(
        service,
        [
            "How can I reset my password?",
            "I forgot my password, how do I change it?",
            "What is the weather today?",
        ]
    )
    repeated = embed_question_text(service, "How can I reset my password?")

    # FP16 reduction order differs between a single input and a padded batch.
    # Require the same semantic direction, not bit-identical coordinates.
    assert cosine(repeated, first) > 0.9999
    assert cosine(first, paraphrase) > cosine(first, unrelated)
    assert cosine(first, paraphrase) > cosine(paraphrase, unrelated)


def test_live_stack_rejects_over_length_input_instead_of_silently_truncating() -> None:
    with pytest.raises(RuntimeError, match="request failed"):
        embed_question_text(get_embedder(), "password " * 17000)
