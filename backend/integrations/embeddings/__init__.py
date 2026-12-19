"""Picks the embedding adapter from settings.

To add a provider: write a class with `embed_texts(texts)` (see
`backend.business.embeddings.TextEmbedder`) in this package, then return it
below for its `EMBEDDING_PROVIDER` name. Business code does not change.
"""

from functools import lru_cache
import logging

from backend.business.embeddings import TextEmbedder
from backend.core.config import settings
from backend.core.embedding_contract import STORED_EMBEDDING_DIMENSION
from backend.integrations.embeddings.openai_compatible import OpenAICompatibleEmbedder
from backend.integrations.embeddings.tei import TeiEmbedder

logger = logging.getLogger(__name__)


@lru_cache
def get_embedder() -> TextEmbedder:
    provider = settings.embedding_provider.strip().lower()
    if provider == "openai_compatible":
        if not settings.embedding_model or not settings.embedding_api_key:
            raise RuntimeError("EMBEDDING_MODEL and EMBEDDING_API_KEY are required for EMBEDDING_PROVIDER=openai_compatible")
        return OpenAICompatibleEmbedder(
            settings.embedding_base_url,
            settings.embedding_api_key,
            settings.embedding_model,
            dimension=STORED_EMBEDDING_DIMENSION,
            batch_size=settings.embedding_request_batch_size,
            timeout_seconds=settings.embedding_timeout_seconds,
        )
    if provider == "tei":
        return TeiEmbedder(
            settings.tei_base_url,
            connect_timeout_seconds=settings.tei_connect_timeout_seconds,
            request_timeout_seconds=settings.tei_request_timeout_seconds,
            retry_attempts=settings.tei_retry_attempts,
        )
    raise RuntimeError(f"Unknown EMBEDDING_PROVIDER: {settings.embedding_provider!r}")


def verify_embedder() -> None:
    """Check the provider serves the model the stored vectors were made with. Raises if not.

    Only TEI exposes its model details; API providers are checked on each response
    (vector size must match the database column).
    """
    embedder = get_embedder()
    if isinstance(embedder, TeiEmbedder):
        info = embedder.verify_server()
        contract = embedder.contract
        logger.info(
            "event=embedding_provider_verified provider=tei model=%s model_revision=%s tei_version=%s "
            "semantic_fingerprint=%s runtime_fingerprint=%s dimension=%s max_client_batch_size=%s dtype=%s",
            info.get("model_id"),
            info.get("model_sha"),
            info.get("version"),
            contract.fingerprint,
            contract.runtime_fingerprint,
            contract.dimension,
            info.get("max_client_batch_size"),
            info.get("model_dtype"),
        )
