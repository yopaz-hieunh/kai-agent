import os
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Database
    DATABASE_URL: str = "postgresql+asyncpg://kai_user:kai_password@localhost:5433/kai_rag"

    # Sync database URL (auto-derived for Celery workers)
    SYNC_DATABASE_URL: str = ""

    # Redis (Celery broker)
    REDIS_URL: str = "redis://localhost:6379/0"
    # OpenAI
    OPENAI_API_KEY: str = ""
    LLM_MODEL: str = "gpt-5"
    TRANSCRIPTION_MODEL: str = "whisper-1"
    FIRECRAWL_API_KEY: str = ""

    # RAG Configuration
    EMBEDDING_MODEL: str = "text-embedding-3-small"
    EMBEDDING_DIMENSION: int = 1536

    # Chunking Config
    MAX_PARENT_TOKENS: int = 1500
    MAX_CHILD_TOKENS: int = 400
    PARENT_OVERLAP_TOKENS: int = 200
    CHILD_OVERLAP_TOKENS: int = 50

    # Storage
    UPLOAD_DIR: str = "uploads"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )

    def get_sync_database_url(self) -> str:
        """Derive sync DB URL from async URL if not explicitly set."""
        if self.SYNC_DATABASE_URL:
            return self.SYNC_DATABASE_URL
        return self.DATABASE_URL.replace("+asyncpg", "+psycopg2").replace(":5433/", ":5433/")


# Instantiate settings
settings = Settings()

# Ensure upload directory exists
os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
