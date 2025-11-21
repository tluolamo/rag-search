"""
Redis cache wrapper with connection pooling and error handling.

Provides a simple functional interface to Redis with automatic serialization,
connection pooling, and graceful degradation on failures.
"""

import json
from typing import Any, TypedDict

from rag_utils import get_logger

logger = get_logger(__name__)

try:
    import redis
    from redis.connection import ConnectionPool

    REDIS_AVAILABLE = True
except ImportError:
    REDIS_AVAILABLE = False
    logger.warning("[RedisCache] redis package not installed. Redis caching will be disabled.")


class _RedisState(TypedDict):
    """Redis connection state (private to this module)."""

    client: Any | None
    enabled: bool


# Module-level state container (using TypedDict for type safety, dict mutation to avoid global keyword)
_redis_state: _RedisState = {
    "client": None,
    "enabled": False,
}


def initialize_redis(
    host: str = "localhost",
    port: int = 6379,
    db: int = 0,
    password: str | None = None,
    *,
    decode_responses: bool = False,
    max_connections: int = 50,
) -> bool:
    """
    Initialize Redis connection.

    Args:
        host: Redis host
        port: Redis port
        db: Redis database number
        password: Redis password (optional)
        decode_responses: Whether to decode responses to strings
        max_connections: Maximum number of connections in pool

    Returns:
        True if connection successful, False otherwise
    """
    _redis_state["enabled"] = REDIS_AVAILABLE

    if not _redis_state["enabled"]:
        logger.warning("[RedisCache] Redis not available - caching layer disabled")
        return False

    try:
        # Create connection pool
        pool = ConnectionPool(
            host=host,
            port=port,
            db=db,
            password=password,
            decode_responses=decode_responses,
            max_connections=max_connections,
        )

        # Create Redis client
        _redis_state["client"] = redis.Redis(connection_pool=pool)

        # Test connection
        if _redis_state["client"] is not None:
            _redis_state["client"].ping()
        logger.info(f"[RedisCache] Connected to Redis at {host}:{port}")
    except Exception:
        logger.exception("[RedisCache] Failed to connect to Redis")
        _redis_state["enabled"] = False
        _redis_state["client"] = None
        return False
    else:
        return True


def is_redis_enabled() -> bool:
    """Check if Redis is enabled and connected."""
    return _redis_state["enabled"] and _redis_state["client"] is not None


def redis_get(key: str) -> Any | None:
    """
    Get value from cache.

    Args:
        key: Cache key

    Returns:
        Cached value (deserialized from JSON) or None if not found/error
    """
    if not _redis_state["enabled"] or _redis_state["client"] is None:
        return None

    try:
        value = _redis_state["client"].get(key)
        if value is None:
            return None

        # Deserialize from JSON
        return json.loads(value)

    except Exception as e:
        logger.warning(f"[RedisCache] Error getting key {key}: {e}")
        return None


def redis_set(key: str, value: Any, ttl: int = 3600) -> bool:
    """
    Set value in cache.

    Args:
        key: Cache key
        value: Value to cache (will be serialized to JSON)
        ttl: Time-to-live in seconds (default: 1 hour)

    Returns:
        True if successful, False otherwise
    """
    if not _redis_state["enabled"] or _redis_state["client"] is None:
        return False

    try:
        # Serialize to JSON
        serialized = json.dumps(value)

        # Set with TTL
        _redis_state["client"].setex(key, ttl, serialized)
    except Exception as e:
        logger.warning(f"[RedisCache] Error setting key {key}: {e}")
        return False
    else:
        return True


def redis_delete(key: str) -> bool:
    """
    Delete key from cache.

    Args:
        key: Cache key

    Returns:
        True if key was deleted, False otherwise
    """
    if not _redis_state["enabled"] or _redis_state["client"] is None:
        return False

    try:
        _redis_state["client"].delete(key)
    except Exception as e:
        logger.warning(f"[RedisCache] Error deleting key {key}: {e}")
        return False
    else:
        return True


def redis_delete_pattern(pattern: str) -> int:
    """
    Delete all keys matching a pattern.

    Args:
        pattern: Key pattern (e.g., "llm:agent123:*")

    Returns:
        Number of keys deleted
    """
    if not _redis_state["enabled"] or _redis_state["client"] is None:
        return 0

    try:
        keys = _redis_state["client"].keys(pattern)
        if not keys:
            return 0

        return _redis_state["client"].delete(*keys)

    except Exception as e:
        logger.warning(f"[RedisCache] Error deleting pattern {pattern}: {e}")
        return 0


def redis_clear() -> bool:
    """
    Clear all keys in current database.

    Returns:
        True if successful, False otherwise
    """
    if not _redis_state["enabled"] or _redis_state["client"] is None:
        return False

    try:
        _redis_state["client"].flushdb()
    except Exception as e:
        logger.warning(f"[RedisCache] Error clearing cache: {e}")
        return False
    else:
        return True


def redis_ping() -> bool:
    """
    Check if Redis connection is alive.

    Returns:
        True if connection is alive, False otherwise
    """
    if not _redis_state["enabled"] or _redis_state["client"] is None:
        return False

    try:
        _redis_state["client"].ping()
    except Exception as e:
        logger.warning(f"[RedisCache] Ping failed: {e}")
        return False
    else:
        return True
