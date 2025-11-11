# backend/config.py
"""
Configuration management for RAG system
"""

from functools import lru_cache
from typing import ClassVar

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment variables"""

    # API Configuration
    API_HOST: str = "0.0.0.0"
    API_PORT: int = 8000
    API_TITLE: str = "RAG Documentation Chat API"
    API_VERSION: str = "1.0.0"
    API_RELOAD: bool = True

    # LLM Configuration
    LLM_PROVIDER: str = "ollama"  # "openai" or "ollama"
    DEFAULT_LLM_MODEL: str = "qwen2.5:0.5b-instruct"  # override via env
    DEFAULT_EMBEDDING_MODEL: str = (
        # "thenlper/gte-small"
        "all-MiniLM-L6-v2"
        # "thenlper/gte-small"
        # "BAAI/bge-base-en-v1.5"
        # "BAAI/bge-large-en-v1.5"
    )
    MAX_TOKENS: int = 2000
    TEMPERATURE: float = 0.7
    OLLAMA_BASE_URL: str = "http://localhost:11434"
    OLLAMA_HTTP_TIMEOUT: float = 120.0  # seconds

    # Crawler Service Configuration
    CRAWLER_SERVICE_URL: str = "http://localhost:8090"  # or http://crawler:8090 in Docker
    CRAWLER_HTTP_TIMEOUT: float = 60.0  # seconds

    # Model context windows (tokens)
    # NOTE: LiteLLM automatically provides context windows for most models.
    # This manual mapping is kept as a fallback for models LiteLLM doesn't recognize.
    MODEL_CONTEXT_WINDOWS: ClassVar[dict] = {
        "dolphin-llama3:8b": 8192,  # DPO-trained, uncensored, excellent for RAG - too slow locally
        "dolphin-mistral:7b": 32768,  # DPO-trained, large context, good for RAG
        # "gemma2:2b-instruct": 8192,  # Instruct-tuned, efficient, decent for RAG
        # "gemma2:9b": 8192,  # Base model, not ideal for RAG (use instruct version)
        # "gpt-3.5-turbo": 4096,  # Instruct-tuned, good for RAG but small context
        # "gpt-4-turbo": 128000,  # Excellent for RAG, huge context, expensive
        # "gpt-4": 8192,  # Excellent for RAG, expensive
        "hermes3:8b": 8192,  # DPO-trained, excellent reasoning, great for RAG, -- too slow locally
        "llama3.1:8b": 8192,  # Instruct-tuned, solid for RAG
        "llama3.2:1b-instruct-q4_0": 4096,  # Instruct-tuned, fast but limited -- fast locally, scored low
        "llama3.2:1b": 4096,  # Base model, not ideal for RAG (use instruct version)
        "llama3.2:3b": 8192,  # Base model, not ideal for RAG (use instruct version)
        "mistral:7b": 32768,  # Instruct-tuned, large context, excellent for RAG
        "neural-chat": 8192,  # Instruct-tuned, decent for RAG
        "nous-hermes2:10.7b": 32768,  # DPO-trained, large context, excellent for RAG
        "openhermes:7b": 8192,  # DPO-trained, optimized for helpfulness, great for RAG
        "phi3:mini": 4096,  # Instruct-tuned, very fast but limited capability -- not fast and not very accurate
        "phi3": 8192,  # Instruct-tuned, decent for RAG
        "qwen2.5:0.5b-instruct": 32768,  # Instruct-tuned, very fast, large context, good for simple RAG
        "qwen2.5:1.5b-instruct": 32768,  # Instruct-tuned, fast, large context, excellent for RAG -- slower, not better
        "qwen2.5:3b-instruct": 32768,  # Instruct-tuned, large context, excellent for RAG -- terrible accuracy
        "qwen2.5:7b-instruct": 32768,  # Instruct-tuned, large context, excellent for RAG
    }

    @property
    def default_context_window(self) -> int:
        """Get context window for default LLM model."""
        return self.MODEL_CONTEXT_WINDOWS.get(self.DEFAULT_LLM_MODEL, 8192)

    # Database Configuration
    # Defaults to shared PostgreSQL container (docker-compose)
    # Tests override with sqlite:///:memory: for isolated test databases
    DATABASE_URL: str = "postgresql+psycopg://rag:ragpassword@db:5432/rag"
    DATABASE_ECHO: bool = False

    # Vector Database Configuration
    # Defaults to shared Chroma container (docker-compose)
    # Tests override CHROMA_SERVER_HOST to use mock or local instance
    CHROMA_SERVER_HOST: str | None = "chroma"
    CHROMA_SERVER_HTTP_PORT: int = 8000
    CHROMA_PERSIST_DIR: str = "/chroma/data"  # Only used if CHROMA_SERVER_HOST is None

    # Cache Configuration
    REDIS_HOST: str = "localhost"
    REDIS_PORT: int = 6379
    REDIS_PASSWORD: str | None = None
    ENABLE_CACHE: bool = False  # Enable caching system
    ENABLE_REDIS_CACHE: bool = False  # Enable Redis distributed cache
    ENABLE_SEMANTIC_CACHE: bool = False  # Enable semantic similarity cache

    # RAG Configuration
    # Semantic Chunking (structure-based, not fixed sizes)
    MIN_CHUNK_SIZE: int = 200  # Merge sections smaller than this
    MAX_CHUNK_SIZE: int = 2400  # Split sections larger than this
    DEFAULT_TOP_K: int = 5  # Number of documents to retrieve
    MIN_RELEVANCE_SCORE: float = 0.7

    # Multi-query retrieval (generate alternative query phrasings for better results)
    USE_MULTIQUERY: bool = True  # Enable multi-query expansion by default
    MULTIQUERY_REWRITES: int = 2  # Number of query variations to generate

    # Answer gating defaults (can be overridden per-QueryEngine via config)
    # Optimized for best accuracy based on evaluation results
    # Note: Confidence is risk-adjusted (retrieval_confidence - llm_guard_risk)
    MIN_CONFIDENCE_TO_ANSWER: float | None = 0.4  # Raised from 0.3 to reduce hallucination
    MIN_TOP1_TO_ANSWER: float | None = 0.4  # Require strong top document
    CAN_ANSWER_CHECK: bool = True  # Enable can-answer check by default
    CAN_ANSWER_MODEL: str | None = None

    # LLM Guard Security (enabled by default for production quality)
    # Risk-adjusted confidence: retrieval_confidence - llm_guard_risk
    # Higher threshold = more sensitive (more blocks, more false positives)
    # Lower threshold = less sensitive (fewer false positives, might miss attacks)
    ENABLE_LLM_GUARD: bool = True
    LLM_GUARD_THRESHOLD: float = 0.7  # Prompt injection detection threshold

    # Conversation History Configuration
    ENABLE_CONVERSATION_HISTORY: bool = True  # Enabled by default
    MAX_HISTORY_TOKEN_RATIO: float = 0.25  # Max 25% of context window for history
    HISTORY_SUMMARIZATION_THRESHOLD: float = 0.5  # Summarize when history exceeds 50% of max ratio

    # Logging Configuration
    LOG_LEVEL: str = "INFO"  # DEBUG, INFO, WARNING, ERROR, CRITICAL
    LOG_FORMAT: str = "console"  # "console" or "json"
    LOG_FILE: str | None = None  # Path to log file (optional)
    LOG_FILE_MAX_BYTES: int = 10 * 1024 * 1024  # 10 MB
    LOG_FILE_BACKUP_COUNT: int = 5

    # Pydantic v2 configuration
    model_config = SettingsConfigDict(
        env_file=".env",
        case_sensitive=True,
    )


@lru_cache
def get_settings() -> Settings:
    """Get cached settings instance"""
    return Settings()


# Export all configs
__all__ = [
    "Settings",
    "get_settings",
]
