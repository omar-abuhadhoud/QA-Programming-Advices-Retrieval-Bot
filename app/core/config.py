from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "postgresql+psycopg://qa_bot:qa_bot@localhost:5432/qa_bot"
    embedding_provider: str = "openrouter"
    embedding_model_name: str = "qwen/qwen3-embedding-8b"
    embedding_dim: int = 4096
    llm_classifier_model_name: str = "openai/gpt-4.1-nano"
    llm_classifier_max_tokens: int = 16
    log_level: str = "INFO"
    openrouter_api_key: str = ""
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
