import os
from typing import List, Optional
from pydantic import AnyHttpUrl
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    PROJECT_NAME: str = "ReadNum AI Workspace"
    API_V1_STR: str = "/api/v1"

    # Database Configuration
    DATABASE_URL: str = "postgresql://postgres:postgres@localhost:5432/readnum"

    # Vector Database Configuration
    CHROMA_PERSIST_DIR: str = "./chroma_db"
    CHROMA_HOST: Optional[str] = None
    CHROMA_PORT: Optional[int] = None

    # AI API Keys
    GEMINI_API_KEY: str
    GEMINI_EMBEDDING_MODEL: str = "models/gemini-embedding-001"
    GEMINI_CHAT_MODEL: str = "gemini-3.5-flash-lite"

    # Firebase Configuration
    FIREBASE_PROJECT_ID: str = "readnum-ai"

    # CORS Configuration
    CORS_ORIGINS: List[str] = ["*"]

    # Configurations configuration
    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", case_sensitive=True, extra="ignore"
    )


settings = Settings(
    _env_file=os.path.join(os.path.dirname(os.path.dirname(__file__)), ".env")
)
