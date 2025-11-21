"""
Cache key generation and TTL strategies.

Provides consistent cache key generation across all cache layers
and configurable TTL strategies for different cache types.
"""

import hashlib
import json
from typing import ClassVar


def get_cache_key(
    prefix: str,
    agent_id: str,
    query: str | None = None,
    normalized_query: str | None = None,
    conversation_id: str | None = None,
    **kwargs,
) -> str:
    """
    Generate a consistent cache key from components.

    Args:
        prefix: Cache type identifier (e.g., "llm", "retrieval", "embedding")
        agent_id: Agent ID for namespace isolation
        query: Original query (optional)
        normalized_query: Normalized query for matching (optional, preferred over query)
        conversation_id: Conversation ID for context-aware caching (optional)
        **kwargs: Additional key components (will be sorted and hashed)

    Returns:
        Cache key string in format: prefix:agent_id:hash
    """
    components = []

    # Use normalized query if provided, otherwise use raw query
    if normalized_query:
        components.append(normalized_query)
    elif query:
        components.append(query)

    # Add conversation ID for context-aware caching
    if conversation_id:
        components.append(f"conv:{conversation_id}")

    # Add any additional components (sorted for consistency)
    if kwargs:
        sorted_kwargs = sorted(kwargs.items())
        components.append(json.dumps(sorted_kwargs, sort_keys=True))

    # Hash all components together
    content = "|".join(str(c) for c in components)
    content_hash = hashlib.sha256(content.encode()).hexdigest()[:16]

    return f"{prefix}:{agent_id}:{content_hash}"


class TTLStrategy:
    """Time-to-live strategies for different cache types."""

    # In-memory LRU cache (fast, local)
    # - Queries and embeddings: 5 minutes (300s)
    # - Small, fast, high churn
    LRU_QUERY_TTL = 300
    LRU_EMBEDDING_TTL = 300

    # Redis distributed cache (cross-instance)
    # - LLM responses: 1 hour (3600s) - expensive to generate
    # - Retrieval results: 30 minutes (1800s) - fairly stable
    # - Embeddings: 15 minutes (900s) - can be regenerated
    REDIS_LLM_TTL = 3600
    REDIS_RETRIEVAL_TTL = 1800
    REDIS_EMBEDDING_TTL = 900

    # Semantic similarity cache (ChromaDB-based)
    # - Similar queries: 2 hours (7200s)
    # - Longer TTL since semantic matching is fuzzy
    SEMANTIC_TTL = 7200

    # Vector cache (for frequently accessed documents)
    # - Document embeddings: 1 day (86400s)
    # - Very stable, rarely changes
    VECTOR_TTL = 86400

    @staticmethod
    def get_ttl(cache_type: str, layer: str = "redis") -> int:
        """
        Get TTL for a given cache type and layer.

        Args:
            cache_type: Type of cached data ("llm", "retrieval", "embedding", "semantic", "vector")
            layer: Cache layer ("lru", "redis", "semantic", "vector")

        Returns:
            TTL in seconds
        """
        # Layer-specific TTLs
        layer_ttls = {
            "lru": TTLStrategy.LRU_QUERY_TTL,
            "semantic": TTLStrategy.SEMANTIC_TTL,
            "vector": TTLStrategy.VECTOR_TTL,
            "redis": {
                "llm": TTLStrategy.REDIS_LLM_TTL,
                "retrieval": TTLStrategy.REDIS_RETRIEVAL_TTL,
                "embedding": TTLStrategy.REDIS_EMBEDDING_TTL,
            },
        }

        # Handle Redis layer with type-specific TTLs
        if layer == "redis":
            redis_ttls = layer_ttls.get("redis", {})
            if isinstance(redis_ttls, dict):
                return redis_ttls.get(cache_type, TTLStrategy.REDIS_LLM_TTL)
            return TTLStrategy.REDIS_LLM_TTL

        # Return layer-specific TTL or default
        ttl_value = layer_ttls.get(layer, 900)
        return ttl_value if isinstance(ttl_value, int) else 900


class CacheStrategy:
    """
    Cache strategy configuration for different operations.

    Defines which layers to use for each operation type.
    """

    # LLM response caching: All layers
    # LRU -> Semantic -> Redis -> LLM
    LLM_LAYERS: ClassVar[list[str]] = ["lru", "semantic", "redis"]

    # Retrieval caching: LRU + Redis + Vector
    # LRU -> Redis -> Vector DB -> Retrieval
    RETRIEVAL_LAYERS: ClassVar[list[str]] = ["lru", "redis", "vector"]

    # Embedding caching: LRU + Redis
    # LRU -> Redis -> Embedding model
    EMBEDDING_LAYERS: ClassVar[list[str]] = ["lru", "redis"]

    @staticmethod
    def get_layers(operation: str) -> list[str]:
        """
        Get cache layers for an operation.

        Args:
            operation: Operation type ("llm", "retrieval", "embedding")

        Returns:
            List of cache layer names in order of lookup
        """
        operation_layers = {
            "llm": CacheStrategy.LLM_LAYERS,
            "retrieval": CacheStrategy.RETRIEVAL_LAYERS,
            "embedding": CacheStrategy.EMBEDDING_LAYERS,
        }
        return operation_layers.get(operation, [])
