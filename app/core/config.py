from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "postgresql+psycopg://qa_bot:qa_bot@localhost:5432/qa_bot"
    embedding_provider: str = "openrouter"
    embedding_model_name: str = "qwen/qwen3-embedding-8b"
    embedding_dim: int = 4096
    llm_classifier_model_name: str = "openai/gpt-4.1-nano"
    llm_classifier_max_tokens: int = 16
    reranker_provider: str = "deepinfra"
    reranker_model_name: str = "Qwen/Qwen3-Reranker-0.6B"
    reranker_instruction: str = "retrieve relevant passages that are similar to the query"
    reranker_candidate_limit: int = 30
    reranker_score_threshold: float = 0.5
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
    openrouter_api_key: str = ""
    deepinfra_api_key: str = ""
    youtube_api_key: str = ""
    telegram_bot_token: str = ""
    api_key: str = ""
    backend_base_url: str = "http://localhost:8000"
    cors_origins: list[str] = ["http://localhost:4200", "http://127.0.0.1:4200"]
    retrieval_limit: int = 3
    indexed_question_guard_similarity_threshold: float = 0.12
    indexed_question_guard_min_token_matches: int = 1
    ask_user_rate_limit_per_hour: int = 20
    ask_global_rate_limit_per_hour: int = 1000

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
