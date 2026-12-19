import math

from backend.core.embedding_contract import EMBEDDING_CONTRACT
from backend.business.embeddings import embed_question_texts
from backend.integrations.embeddings import get_embedder, verify_embedder


def cosine(left: list[float], right: list[float]) -> float:
    numerator = sum(a * b for a, b in zip(left, right, strict=True))
    left_norm = math.sqrt(sum(value * value for value in left))
    right_norm = math.sqrt(sum(value * value for value in right))
    return numerator / (left_norm * right_norm)


def main() -> None:
    questions = [
        "How can I reset my password?",
        "I forgot my password, how do I change it?",
        "What is the weather today?",
    ]
    verify_embedder()
    first, paraphrase, unrelated = embed_question_texts(get_embedder(), questions)
    paraphrase_score = cosine(first, paraphrase)
    unrelated_scores = [cosine(first, unrelated), cosine(paraphrase, unrelated)]

    print(f"fingerprint={EMBEDDING_CONTRACT.fingerprint}")
    print(f"password_paraphrase_cosine={paraphrase_score:.6f}")
    print(f"password_vs_weather_cosine={unrelated_scores[0]:.6f}")
    print(f"paraphrase_vs_weather_cosine={unrelated_scores[1]:.6f}")
    if paraphrase_score <= max(unrelated_scores):
        raise SystemExit("Semantic smoke test failed: the paraphrase did not rank first")
    print("Semantic smoke test passed. Calibrate any future acceptance threshold on labeled production questions.")


if __name__ == "__main__":
    main()
