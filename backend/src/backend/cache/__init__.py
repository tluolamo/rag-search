"""
Multi-layer caching system for RAG pipeline.

Provides:
- In-memory LRU cache (fastest, local)
- Semantic similarity cache (ChromaDB-based)
- Redis distributed cache (cross-instance)
- Automatic cache key generation and normalization
- Cache metrics and monitoring
"""

from .manager import (
    CacheState,
    create_cache_manager,
    get_embedding,
    get_llm_response,
    get_metrics,
    get_retrieval_results,
    invalidate_agent,
    set_embedding,
    set_llm_response,
    set_retrieval_results,
)
from .metrics import (
    CacheTimer,
    MetricsState,
    create_metrics,
    get_cache_metrics,
    get_layer_metrics,
    get_overall_metrics,
    get_summary,
    record_error,
    record_hit,
    record_miss,
    reset_metrics,
)
from .normalizer import get_query_variations, normalize_query
from .redis_cache import (
    initialize_redis,
    is_redis_enabled,
    redis_clear,
    redis_delete,
    redis_delete_pattern,
    redis_get,
    redis_ping,
    redis_set,
)
from .semantic_cache import SemanticCache, get_semantic_cache
from .strategies import CacheStrategy, TTLStrategy, get_cache_key

__all__ = [
    "CacheState",
    "CacheStrategy",
    "CacheTimer",
    "MetricsState",
    "SemanticCache",
    "TTLStrategy",
    "create_cache_manager",
    "create_metrics",
    "get_cache_key",
    "get_cache_metrics",
    "get_embedding",
    "get_layer_metrics",
    "get_llm_response",
    "get_metrics",
    "get_overall_metrics",
    "get_query_variations",
    "get_retrieval_results",
    "get_semantic_cache",
    "get_summary",
    "initialize_redis",
    "invalidate_agent",
    "is_redis_enabled",
    "normalize_query",
    "record_error",
    "record_hit",
    "record_miss",
    "redis_clear",
    "redis_delete",
    "redis_delete_pattern",
    "redis_get",
    "redis_ping",
    "redis_set",
    "reset_metrics",
    "set_embedding",
    "set_llm_response",
    "set_retrieval_results",
]
