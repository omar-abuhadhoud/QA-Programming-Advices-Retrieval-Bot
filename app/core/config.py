from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "postgresql+psycopg://qa_bot:qa_bot@localhost:5432/qa_bot"
    embedding_provider: str = "qwen"
    embedding_model_name: str = "Qwen/Qwen3-Embedding-0.6B"
    embedding_dim: int = 1024
    openrouter_api_key: str = ""
    youtube_api_key: str = ""
    telegram_bot_token: str = ""
    backend_base_url: str = "http://localhost:8000"
    retrieval_limit: int = 3

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
