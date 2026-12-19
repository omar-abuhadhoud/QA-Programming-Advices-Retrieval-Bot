import hashlib
import json
from dataclasses import asdict, dataclass


@dataclass(frozen=True)
class EmbeddingContract:
    semantic_contract_version: str = "qwen3-question-similarity-v1"
    model_id: str = "Qwen/Qwen3-Embedding-0.6B"
    model_revision: str = "97b0c614be4d77ee51c0cef4e5f07c00f9eb65b3"
    tei_version: str = "1.9.3"
    tei_git_sha: str = "06670157fb6c1523482219bdb2d1660277d38088"
    tei_image: str = "ghcr.io/huggingface/text-embeddings-inference:cuda-1.9.3"
    tei_image_digest: str = "sha256:84bf2441cc388266613ebfe6692799db59f32b844dd95ab998ddee5eba84975a"
    accelerator: str = "cuda"
    dimension: int = 1024
    normalize: bool = True
    pooling: str = "last_token"
    dtype: str = "float16"
    max_input_length: int = 32768
    truncate: bool = False
    server_auto_truncate: bool = False
    truncation_direction: str = "right"
    instruction: str | None = None
    preprocessing_version: str = "question-normalization-v1"
    similarity_metric: str = "cosine"
    max_batch_tokens: int = 32768
    max_client_batch_size: int = 128
    max_concurrent_requests: int = 512
    requested_max_batch_requests: int = 128
    effective_max_batch_requests: int = 128
    tokenization_workers: int = 16

    @property
    def image_reference(self) -> str:
        return f"{self.tei_image}@{self.tei_image_digest}"

    @property
    def semantic_payload(self) -> dict[str, object]:
        return {
            "semantic_contract_version": self.semantic_contract_version,
            "model_id": self.model_id,
            "model_revision": self.model_revision,
            "dimension": self.dimension,
            "normalize": self.normalize,
            "pooling": self.pooling,
            "instruction": self.instruction,
            "preprocessing_version": self.preprocessing_version,
            "similarity_metric": self.similarity_metric,
        }

    @property
    def fingerprint(self) -> str:
        """Fingerprint only values that determine semantic vector compatibility."""
        payload = json.dumps(self.semantic_payload, sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()

    @property
    def runtime_fingerprint(self) -> str:
        """Fingerprint the complete runtime for diagnostics, never DB compatibility."""
        payload = json.dumps(asdict(self), sort_keys=True, separators=(",", ":"))
        return hashlib.sha256(payload.encode("utf-8")).hexdigest()


EMBEDDING_CONTRACT = EmbeddingContract()  # the local TEI setup (Qwen3-Embedding-0.6B, 1024 dims)

# Size of question_intervals.embedding. The configured embedding provider must
# return vectors of this size; Qwen/Qwen3-Embedding-8B returns 4096 by default.
# Changing it needs a migration and re-embedding every record.
STORED_EMBEDDING_DIMENSION = 4096
