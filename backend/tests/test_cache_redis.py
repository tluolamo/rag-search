"""
Unit tests for Redis cache operations.

Tests:
- Redis connection and initialization
- Set and get operations
- Deletion and pattern-based deletion
- TTL expiration
- Error handling
"""

import time
from unittest.mock import MagicMock, patch

import pytest

from backend.cache import (
    initialize_redis,
    is_redis_enabled,
    redis_clear,
    redis_delete,
    redis_delete_pattern,
    redis_get,
    redis_ping,
    redis_set,
)


class TestRedisCache:
    """Test Redis cache wrapper."""

    @pytest.fixture
    def redis_cache(self):
        """Initialize Redis connection for testing."""
        # Try to connect to Redis, skip tests if not available
        success = initialize_redis(host="localhost", port=6379)
        if not success:
            pytest.skip("Redis not available")

        # Clear any existing test keys
        redis_delete_pattern("test:*")
        yield

        # Cleanup after test
        redis_delete_pattern("test:*")

    @pytest.mark.usefixtures("redis_cache")
    def test_set_and_get(self):
        """Test basic set and get operations."""
        key = "test:simple"
        value = {"answer": "hello world", "confidence": 0.95}

        # Set value
        assert redis_set(key, value, ttl=60)

        # Get value
        retrieved = redis_get(key)
        assert retrieved == value

    @pytest.mark.usefixtures("redis_cache")
    def test_get_nonexistent(self):
        """Test getting nonexistent key."""
        result = redis_get("test:nonexistent")
        assert result is None

    @pytest.mark.usefixtures("redis_cache")
    def test_delete(self):
        """Test deleting a key."""
        key = "test:delete"
        redis_set(key, "value", ttl=60)

        assert redis_delete(key)
        assert redis_get(key) is None

    @pytest.mark.usefixtures("redis_cache")
    def test_delete_pattern(self):
        """Test pattern-based deletion."""
        # Set multiple keys
        redis_set("test:pattern:1", "value1", ttl=60)
        redis_set("test:pattern:2", "value2", ttl=60)
        redis_set("test:other", "value3", ttl=60)

        # Delete pattern
        deleted = redis_delete_pattern("test:pattern:*")
        assert deleted == 2

        # Verify only pattern keys were deleted
        assert redis_get("test:pattern:1") is None
        assert redis_get("test:pattern:2") is None
        assert redis_get("test:other") == "value3"

    @pytest.mark.usefixtures("redis_cache")
    def test_ttl_expiration(self):
        """Test TTL expiration (short TTL for testing)."""
        key = "test:ttl"
        redis_set(key, "value", ttl=1)  # 1 second TTL

        # Should exist immediately
        assert redis_get(key) == "value"

        # Wait for expiration
        time.sleep(1.1)

        # Should be gone
        assert redis_get(key) is None

    @pytest.mark.usefixtures("redis_cache")
    def test_ping(self):
        """Test connection health check."""
        assert redis_ping() is True

    def test_redis_unavailable(self):
        """Test Redis operations when Redis is unavailable."""
        with patch("backend.cache.redis_cache.REDIS_AVAILABLE", new=False):
            success = initialize_redis(host="localhost", port=6379)
            assert success is False
            assert redis_get("test_key") is None
            assert redis_set("test_key", "value") is False
            assert redis_delete("test_key") is False
            assert redis_delete_pattern("test:*") == 0
            assert redis_clear() is False
            assert redis_ping() is False

    def test_redis_connection_failure(self):
        """Test Redis connection failure handling."""
        with patch("redis.Redis") as mock_redis_class:
            mock_client = MagicMock()
            mock_client.ping.side_effect = Exception("Connection refused")
            mock_redis_class.return_value = mock_client
            success = initialize_redis(host="bad_host", port=9999)
            assert success is False

    def test_redis_json_decode_error(self):
        """Test handling of JSON decode errors."""
        success = initialize_redis(host="localhost", port=6379)
        if success:
            with patch.dict(
                "backend.cache.redis_cache._redis_state", {"client": MagicMock(), "enabled": True}
            ) as mock_state:
                mock_client = mock_state["client"]
                mock_client.get.return_value = b"invalid json{"
                result = redis_get("test_key")
                assert result is None

    def test_redis_serialization_error(self):
        """Test handling of serialization errors."""
        if is_redis_enabled():

            class UnserializableObject:
                pass

            obj = UnserializableObject()
            success = redis_set("test_key", obj)
            assert success is False

    def test_redis_delete_error(self):
        """Test handling of delete errors."""
        if is_redis_enabled():
            with patch.dict(
                "backend.cache.redis_cache._redis_state", {"client": MagicMock(), "enabled": True}
            ) as mock_state:
                mock_client = mock_state["client"]
                mock_client.delete.side_effect = Exception("Redis error")
                success = redis_delete("test_key")
                assert success is False

    def test_redis_delete_pattern_errors(self):
        """Test handling of delete pattern errors."""
        if not is_redis_enabled():
            return
        # Test keys() error
        with patch.dict(
            "backend.cache.redis_cache._redis_state", {"client": MagicMock(), "enabled": True}
        ) as mock_state:
            mock_client = mock_state["client"]
            mock_client.keys.side_effect = Exception("Keys error")
            deleted = redis_delete_pattern("test:*")
            assert deleted == 0
        # Test no matching keys
        with patch.dict(
            "backend.cache.redis_cache._redis_state", {"client": MagicMock(), "enabled": True}
        ) as mock_state:
            mock_client = mock_state["client"]
            mock_client.keys.return_value = []
            deleted = redis_delete_pattern("nonexistent:*")
            assert deleted == 0

    def test_redis_clear_error(self):
        """Test handling of clear errors."""
        if is_redis_enabled():
            with patch.dict(
                "backend.cache.redis_cache._redis_state", {"client": MagicMock(), "enabled": True}
            ) as mock_state:
                mock_client = mock_state["client"]
                mock_client.flushdb.side_effect = Exception("Flush error")
                success = redis_clear()
                assert success is False

    def test_redis_ping_error(self):
        """Test handling of ping errors."""
        if is_redis_enabled():
            with patch.dict(
                "backend.cache.redis_cache._redis_state", {"client": MagicMock(), "enabled": True}
            ) as mock_state:
                mock_client = mock_state["client"]
                mock_client.ping.side_effect = Exception("Ping failed")
                is_alive = redis_ping()
                assert is_alive is False
