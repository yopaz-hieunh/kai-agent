import os
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    # Database
    DATABASE_URL: str = "postgresql+asyncpg://kai_user:kai_password@localhost:5432/kai_rag"
    
    # OpenAI
    OPENAI_API_KEY: str = ""
    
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

# Instantiate settings
settings = Settings()

# Ensure upload directory exists
os.makedirs(settings.UPLOAD_DIR, exist_ok=True)
