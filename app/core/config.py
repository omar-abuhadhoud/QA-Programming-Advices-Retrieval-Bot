from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "postgresql+psycopg://qa_bot:qa_bot@localhost:5432/qa_bot"
    embedding_provider: str = "openrouter"
    embedding_model_name: str = "qwen/qwen3-embedding-8b"
    embedding_dim: int = 4096
    openrouter_api_key: str = ""
    youtube_api_key: str = ""
    telegram_bot_token: str = ""
    api_key: str = ""
    backend_base_url: str = "http://localhost:8000"
    cors_origins: list[str] = ["http://localhost:4200", "http://127.0.0.1:4200"]
    retrieval_limit: int = 3
    ask_user_rate_limit_per_hour: int = 20
    ask_global_rate_limit_per_hour: int = 1000

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
