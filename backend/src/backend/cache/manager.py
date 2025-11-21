"""
Multi-layer cache manager.

Coordinates lookups across multiple cache layers:
1. In-memory LRU cache (fastest, local)
2. Redis distributed cache (cross-instance)
3. Semantic similarity cache (ChromaDB-based, for LLM responses)

Provides automatic fallback and cache warming.
"""

from __future__ import annotations

from typing import Any, TypedDict

from backend.vector_store import get_chroma_client
from rag_utils import get_logger

from .metrics import CacheTimer, create_metrics, get_summary, record_hit, record_miss
from .normalizer import normalize_query
from .redis_cache import (
    initialize_redis,
    is_redis_enabled,
    redis_delete_pattern,
    redis_get,
    redis_set,
)
from .semantic_cache import SemanticCache
from .strategies import TTLStrategy, get_cache_key

logger = get_logger(__name__)


class CacheState(TypedDict):
    """Cache state dictionary."""

    enable_redis: bool
    enable_semantic: bool
    semantic_cache: Any | None
    metrics: Any
    lru_cache: dict[str, Any]
    lru_maxsize: int


def create_cache_manager(
    *,
    enable_redis: bool = True,
    enable_semantic: bool = True,
    redis_host: str = "localhost",
    redis_port: int = 6379,
    embedding_model: str | None = None,
    semantic_similarity_threshold: float = 0.90,
) -> CacheState:
    """
    Create cache manager state.

    Args:
        enable_redis: Enable Redis distributed cache
        enable_semantic: Enable semantic similarity cache
        redis_host: Redis host
        redis_port: Redis port
        embedding_model: Embedding model for semantic cache
        semantic_similarity_threshold: Minimum similarity for semantic cache hits (0-1)

    Returns:
        Cache state dictionary
    """
    state: CacheState = {
        "enable_redis": enable_redis,
        "enable_semantic": enable_semantic,
        "semantic_cache": None,
        "metrics": create_metrics(),
        "lru_cache": {},
        "lru_maxsize": 1000,
    }

    # Initialize Redis if enabled
    if enable_redis:
        success = initialize_redis(host=redis_host, port=redis_port)
        if not success:
            logger.warning("[Cache] Redis cache disabled")
            state["enable_redis"] = False
        else:
            state["enable_redis"] = True

    # Initialize semantic cache if enabled
    if enable_semantic:
        try:
            chroma = get_chroma_client()
            cache_collection = chroma.get_or_create_collection(
                name="semantic_query_cache",
                metadata={"description": "Semantic cache for LLM query-response pairs"},
            )
            state["semantic_cache"] = SemanticCache(
                collection=cache_collection,
                embedding_model=embedding_model,
                similarity_threshold=semantic_similarity_threshold,
            )
            logger.info(f"[Cache] Semantic cache enabled (threshold={semantic_similarity_threshold})")
        except Exception as e:
            logger.warning(f"[Cache] Failed to initialize semantic cache: {e}")
            state["enable_semantic"] = False

    logger.info(f"[Cache] Initialized (redis={state['enable_redis']}, semantic={state['enable_semantic']})")
    return state


def _check_lru_cache(state: CacheState, cache_key: str, query: str) -> str | None:
    """Check LRU cache layer."""
    with CacheTimer() as timer:
        result = state["lru_cache"].get(cache_key)
        if result is not None:
            record_hit(state["metrics"], "lru", timer.elapsed_ms)
            logger.debug(f"[Cache] LRU hit for query: {query[:50]}...")
            return result
        record_miss(state["metrics"], "lru", timer.elapsed_ms)
    return None


def _check_semantic_cache(state: CacheState, agent_id: str, query: str, cache_key: str) -> str | None:
    """Check semantic cache layer."""
    if not (state["enable_semantic"] and state["semantic_cache"]):
        return None

    with CacheTimer() as timer:
        try:
            result = state["semantic_cache"].get(agent_id=agent_id, query=query)
            if result is not None:
                record_hit(state["metrics"], "semantic", timer.elapsed_ms)
                logger.debug(f"[Cache] Semantic hit for query: {query[:50]}...")
                _set_in_lru(state, cache_key, result)
                return result
        except Exception as e:
            logger.warning(f"[Cache] Semantic cache lookup failed: {e}")
        record_miss(state["metrics"], "semantic", timer.elapsed_ms)
    return None


def _check_redis_cache(state: CacheState, cache_key: str, query: str) -> str | None:
    """Check Redis cache layer."""
    if not (state["enable_redis"] and is_redis_enabled()):
        return None

    with CacheTimer() as timer:
        result = redis_get(cache_key)
        if result is not None:
            record_hit(state["metrics"], "redis", timer.elapsed_ms)
            logger.debug(f"[Cache] Redis hit for query: {query[:50]}...")
            _set_in_lru(state, cache_key, result)
            return result
        record_miss(state["metrics"], "redis", timer.elapsed_ms)
    return None


def get_llm_response(
    state: CacheState,
    agent_id: str,
    query: str,
    conversation_id: str | None = None,
) -> str | None:
    """Get cached LLM response."""
    normalized = normalize_query(query)
    cache_key = get_cache_key(
        prefix="llm",
        agent_id=agent_id,
        normalized_query=normalized,
        conversation_id=conversation_id,
    )

    # Try each cache layer in order
    result = _check_lru_cache(state, cache_key, query)
    if result is not None:
        return result

    result = _check_semantic_cache(state, agent_id, query, cache_key)
    if result is not None:
        return result

    return _check_redis_cache(state, cache_key, query)


def set_llm_response(
    state: CacheState,
    agent_id: str,
    query: str,
    response: str,
    conversation_id: str | None = None,
):
    """Cache LLM response across all layers."""
    normalized = normalize_query(query)
    cache_key = get_cache_key(
        prefix="llm",
        agent_id=agent_id,
        normalized_query=normalized,
        conversation_id=conversation_id,
    )

    _set_in_lru(state, cache_key, response)

    if state["enable_redis"] and is_redis_enabled():
        ttl = TTLStrategy.get_ttl("llm", "redis")
        redis_set(cache_key, response, ttl)

    if state["enable_semantic"] and state["semantic_cache"]:
        try:
            state["semantic_cache"].set(
                agent_id=agent_id,
                query=query,
                response=response,
                conversation_id=conversation_id,
            )
        except Exception as e:
            logger.warning(f"[Cache] Failed to store in semantic cache: {e}")

    logger.debug(f"[Cache] Cached LLM response for query: {query[:50]}...")


def get_retrieval_results(
    state: CacheState,
    agent_id: str,
    query: str,
) -> list | None:
    """Get cached retrieval results."""
    normalized = normalize_query(query)
    cache_key = get_cache_key(
        prefix="retrieval",
        agent_id=agent_id,
        normalized_query=normalized,
    )

    # Layer 1: LRU
    with CacheTimer() as timer:
        result = state["lru_cache"].get(cache_key)
        if result is not None:
            record_hit(state["metrics"], "lru", timer.elapsed_ms)
            return result
        record_miss(state["metrics"], "lru", timer.elapsed_ms)

    # Layer 2: Redis
    if state["enable_redis"] and is_redis_enabled():
        with CacheTimer() as timer:
            result = redis_get(cache_key)
            if result is not None:
                record_hit(state["metrics"], "redis", timer.elapsed_ms)
                _set_in_lru(state, cache_key, result)
                return result
            record_miss(state["metrics"], "redis", timer.elapsed_ms)

    return None


def set_retrieval_results(
    state: CacheState,
    agent_id: str,
    query: str,
    results: list,
):
    """Cache retrieval results."""
    normalized = normalize_query(query)
    cache_key = get_cache_key(
        prefix="retrieval",
        agent_id=agent_id,
        normalized_query=normalized,
    )

    _set_in_lru(state, cache_key, results)

    if state["enable_redis"] and is_redis_enabled():
        ttl = TTLStrategy.get_ttl("retrieval", "redis")
        redis_set(cache_key, results, ttl)


def get_embedding(
    state: CacheState,
    text: str,
    model: str,
) -> list | None:
    """Get cached embedding."""
    cache_key = get_cache_key(
        prefix="embedding",
        agent_id=model,
        query=text,
    )

    # Layer 1: LRU
    with CacheTimer() as timer:
        result = state["lru_cache"].get(cache_key)
        if result is not None:
            record_hit(state["metrics"], "lru", timer.elapsed_ms)
            return result
        record_miss(state["metrics"], "lru", timer.elapsed_ms)

    # Layer 2: Redis
    if state["enable_redis"] and is_redis_enabled():
        with CacheTimer() as timer:
            result = redis_get(cache_key)
            if result is not None:
                record_hit(state["metrics"], "redis", timer.elapsed_ms)
                _set_in_lru(state, cache_key, result)
                return result
            record_miss(state["metrics"], "redis", timer.elapsed_ms)

    return None


def set_embedding(
    state: CacheState,
    text: str,
    model: str,
    embedding: list,
):
    """Cache embedding."""
    cache_key = get_cache_key(
        prefix="embedding",
        agent_id=model,
        query=text,
    )

    _set_in_lru(state, cache_key, embedding)

    if state["enable_redis"] and is_redis_enabled():
        ttl = TTLStrategy.get_ttl("embedding", "redis")
        redis_set(cache_key, embedding, ttl)


def invalidate_agent(state: CacheState, agent_id: str):
    """Invalidate all caches for an agent."""
    logger.info(f"[Cache] Invalidating caches for agent: {agent_id}")

    if state["enable_redis"] and is_redis_enabled():
        patterns = [f"llm:{agent_id}:*", f"retrieval:{agent_id}:*"]
        for pattern in patterns:
            deleted = redis_delete_pattern(pattern)
            logger.debug(f"[Cache] Deleted {deleted} keys matching {pattern}")

    state["lru_cache"].clear()
    logger.debug("[Cache] Cleared LRU cache")

    if state["enable_semantic"] and state["semantic_cache"]:
        try:
            deleted = state["semantic_cache"].invalidate_agent(agent_id)
            logger.debug(f"[Cache] Deleted {deleted} semantic cache entries")
        except Exception as e:
            logger.warning(f"[Cache] Failed to invalidate semantic cache: {e}")


def get_metrics(state: CacheState) -> dict:
    """Get cache performance metrics."""
    return get_summary(state["metrics"])


def _set_in_lru(state: CacheState, key: str, value: Any):
    """Set in in-memory LRU cache."""
    if len(state["lru_cache"]) >= state["lru_maxsize"]:
        oldest_key = next(iter(state["lru_cache"]))
        del state["lru_cache"][oldest_key]
    state["lru_cache"][key] = value
