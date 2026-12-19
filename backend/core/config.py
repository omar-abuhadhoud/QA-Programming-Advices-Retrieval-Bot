from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "postgresql+psycopg://qa_bot:qa_bot@localhost:5432/qa_bot"
    tei_base_url: str = "http://localhost:8080"
    tei_connect_timeout_seconds: float = 5.0
    tei_request_timeout_seconds: float = 60.0
    tei_retry_attempts: int = 3
    reranker_provider: str = "deepinfra"
    reranker_model_name: str = "Qwen/Qwen3-Reranker-0.6B"
    reranker_instruction: str = "retrieve relevant passages that are similar to the query"
    reranker_candidate_limit: int = 30
    reranker_score_threshold: float = 0.2
    # Without a reranker: minimum cosine similarity a record needs. From the logs, real questions top out at
    # 0.58-0.77 and noise ("اه", "انا محبط") at about 0.42, so 0.5 sits in the gap. shortcut: fixed value, make it dynamic later.
    semantic_score_threshold: float = 0.5
    log_level: str = "INFO"
    log_level_api: str | None = None
    log_level_ingestion: str | None = None
    log_level_retrieval: str | None = None
    log_level_llm: str | None = None
    log_level_embedding: str | None = None
    log_level_reranker: str | None = None
    log_file: str = "logs/backend.log"
    log_file_api: str = "logs/api.log"
    log_file_ingestion: str = "logs/ingestion.log"
    log_file_retrieval: str = "logs/retrieval.log"
    log_file_llm: str = "logs/llm.log"
    log_file_embedding: str = "logs/embedding.log"
    log_file_reranker: str = "logs/reranker.log"
    deepinfra_api_key: str = ""
    youtube_api_key: str = ""
    # No login: every request acts as this user.
    auth_default_username: str = "ohadhoud"
    cors_origins: list[str] = ["http://localhost:4200", "http://127.0.0.1:4200"]
    # Which adapter in backend/integrations/llm writes answers: "openai_compatible" or "none".
    # openai_compatible works with any OpenAI-format API, e.g. DeepInfra
    # (https://api.deepinfra.com/v1/openai) or OpenRouter (https://openrouter.ai/api/v1).
    llm_provider: str = "none"
    llm_base_url: str = "https://api.deepinfra.com/v1/openai"
    llm_api_key: str = ""
    llm_model: str = ""
    llm_temperature: float = 0.2
    llm_max_tokens: int = 800
    llm_timeout_seconds: float = 60.0
    # How much the model thinks before answering, as the provider's reasoning effort
    # (OpenRouter: none, minimal, low, medium, high, xhigh, max). Empty: the model's default.
    llm_reasoning_effort: str = ""
    # Room for the refined answer: the longest transcripts are a few thousand words.
    refinement_max_tokens: int = 6000
    # Refinement calls in flight at once, one record per call.
    refinement_concurrency: int = 5
    # Chat: how many retrieved records the model answers from, and its output limit (thinking included).
    chat_top_k: int = 5
    chat_max_tokens: int = 10000
    # How many earlier turns of the session (question and answer) the model sees, for follow-up questions.
    chat_history_turns: int = 2
    # Which adapter in backend/integrations/embeddings embeds records: "openai_compatible" or "tei".
    embedding_provider: str = "tei"
    embedding_base_url: str = "https://api.deepinfra.com/v1/openai"
    embedding_api_key: str = ""
    embedding_model: str = "Qwen/Qwen3-Embedding-8B"
    embedding_request_batch_size: int = 64
    embedding_timeout_seconds: float = 60.0
    # Questions per batch in the embedding job; each batch is saved before the next.
    embedding_job_batch_size: int = 128
    # Check at API startup that the embedding provider serves the expected model. Turn off to run without it.
    verify_embeddings_on_startup: bool = True
    # Which adapter in backend/integrations/transcription transcribes answers; "none" skips transcription.
    # "local_service" = the local Transcriber app's HTTP service at transcriber_base_url.
    transcription_provider: str = "none"
    transcriber_base_url: str = "http://127.0.0.1:8765"
    transcriber_connect_timeout_seconds: float = 10.0
    # The last question of a video has no end; its answer is taken to run this long.
    transcription_open_end_seconds: int = 900

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
