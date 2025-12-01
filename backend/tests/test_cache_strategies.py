"""
Unit tests for cache strategy and metrics tracking.

Tests:
- TTL strategy configuration
- Cache metrics initialization and tracking
- Hit/miss recording
- Hit rate calculation
- Metrics reset and summary
"""

import time

from backend.cache import (
    CacheTimer,
    create_metrics,
    get_layer_metrics,
    get_overall_metrics,
    get_summary,
    record_hit,
    record_miss,
    reset_metrics,
)
from backend.cache.strategies import TTLStrategy


class TestTTLStrategy:
    """Test TTL strategy configuration."""

    def test_lru_ttl(self):
        """Test LRU cache TTLs."""
        assert TTLStrategy.get_ttl("query", "lru") == 300
        assert TTLStrategy.get_ttl("embedding", "lru") == 300

    def test_redis_ttl(self):
        """Test Redis cache TTLs."""
        assert TTLStrategy.get_ttl("llm", "redis") == 3600
        assert TTLStrategy.get_ttl("retrieval", "redis") == 1800
        assert TTLStrategy.get_ttl("embedding", "redis") == 900

    def test_semantic_ttl(self):
        """Test semantic cache TTLs."""
        assert TTLStrategy.get_ttl("anything", "semantic") == 7200

    def test_vector_ttl(self):
        """Test vector cache TTLs."""
        assert TTLStrategy.get_ttl("anything", "vector") == 86400


class TestCacheMetrics:
    """Test cache metrics tracking."""

    def test_metrics_initialization(self):
        """Test metrics start at zero."""
        metrics = create_metrics()

        overall = get_overall_metrics(metrics)
        assert overall.hits == 0
        assert overall.misses == 0
        assert overall.errors == 0
        assert abs(overall.hit_rate - 0.0) < 0.01

    def test_record_hit(self):
        """Test recording cache hits."""
        metrics = create_metrics()

        record_hit(metrics, "redis", latency_ms=10.5)
        record_hit(metrics, "redis", latency_ms=20.0)

        layer_metrics = get_layer_metrics(metrics, "redis")
        assert layer_metrics.hits == 2
        assert layer_metrics.misses == 0
        assert abs(layer_metrics.total_latency_ms - 30.5) < 0.1
        assert abs(layer_metrics.avg_latency_ms - 15.25) < 0.1

    def test_record_miss(self):
        """Test recording cache misses."""
        metrics = create_metrics()

        record_miss(metrics, "redis", latency_ms=5.0)

        layer_metrics = get_layer_metrics(metrics, "redis")
        assert layer_metrics.hits == 0
        assert layer_metrics.misses == 1

    def test_hit_rate_calculation(self):
        """Test hit rate calculation."""
        metrics = create_metrics()

        record_hit(metrics, "redis")
        record_hit(metrics, "redis")
        record_miss(metrics, "redis")

        layer_metrics = get_layer_metrics(metrics, "redis")
        # 2 hits out of 3 total = 66.67%
        assert abs(layer_metrics.hit_rate - 66.67) < 0.1

    def test_overall_metrics(self):
        """Test overall metrics across all layers."""
        metrics = create_metrics()

        record_hit(metrics, "lru")
        record_hit(metrics, "redis")
        record_miss(metrics, "redis")

        overall = get_overall_metrics(metrics)
        assert overall.hits == 2
        assert overall.misses == 1
        assert overall.total_requests == 3

    def test_metrics_reset(self):
        """Test metrics reset."""
        metrics = create_metrics()

        record_hit(metrics, "redis")
        record_miss(metrics, "redis")

        reset_metrics(metrics)

        overall = get_overall_metrics(metrics)
        assert overall.hits == 0
        assert overall.misses == 0

    def test_get_summary(self):
        """Test metrics summary format."""
        metrics = create_metrics()

        record_hit(metrics, "lru", latency_ms=5.0)
        record_hit(metrics, "redis", latency_ms=10.0)
        record_miss(metrics, "redis", latency_ms=8.0)

        summary = get_summary(metrics)

        assert "overall" in summary
        assert "layers" in summary
        assert summary["overall"]["hits"] == 2
        assert summary["overall"]["misses"] == 1
        assert "lru" in summary["layers"]
        assert "redis" in summary["layers"]


class TestCacheTimer:
    """Test cache timing utility."""

    def test_timer_context_manager(self):
        """Test timer as context manager."""
        with CacheTimer() as timer:
            time.sleep(0.01)  # Sleep 10ms

        # Should be around 10ms
        assert 8 < timer.elapsed_ms < 20
