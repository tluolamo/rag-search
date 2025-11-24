"""
Crawler Service Configuration (separate from backend)
"""

from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class CrawlerSettings(BaseSettings):
    # Service
    HOST: str = "0.0.0.0"
    PORT: int = 8090

    # Crawl behavior
    CRAWL_MAX_DEPTH: int = 1  # 0 = only the starting page
    CRAWL_MAX_PAGES: int = 20  # safety cap
    CRAWL_SAME_DOMAIN: bool = True
    REQUEST_TIMEOUT: float = 5.0  # seconds

    # Input/download safety caps
    MAX_URL_LENGTH: int = 2048
    MAX_AGENT_ID_LENGTH: int = 64
    MAX_DOWNLOAD_SIZE_BYTES: int = 5_000_000  # ~5 MB per single fetch

    # Storage Configuration
    # Defaults to shared PostgreSQL and Chroma containers (docker-compose)
    # Tests override with temporary/in-memory databases
    DATABASE_URL: str = "postgresql+psycopg://rag:ragpassword@db:5432/rag"
    CHROMA_PERSIST_DIR: str = "/chroma/data"  # Only used if CHROMA_SERVER_HOST is None
    CHROMA_SERVER_HOST: str | None = "chroma"  # Use shared Chroma container by default
    CHROMA_SERVER_HTTP_PORT: int = 8000

    # Embeddings
    EMBEDDING_MODEL: str = "all-MiniLM-L6-v2"

    # Pydantic v2 settings
    model_config = SettingsConfigDict(
        env_file=".env",
        case_sensitive=True,
    )


@lru_cache
def get_settings() -> CrawlerSettings:
    return CrawlerSettings()
