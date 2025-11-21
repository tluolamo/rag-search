"""
Cache metrics tracking and reporting.

Tracks cache hits, misses, and performance across all cache layers.
"""

from __future__ import annotations

import time
from collections import defaultdict
from dataclasses import dataclass
from typing import Any, TypedDict


@dataclass
class LayerMetrics:
    """Metrics for a single cache layer."""

    hits: int = 0
    misses: int = 0
    errors: int = 0
    total_latency_ms: float = 0.0

    @property
    def total_requests(self) -> int:
        """Total requests (hits + misses, excluding errors)."""
        return self.hits + self.misses

    @property
    def hit_rate(self) -> float:
        """Cache hit rate as percentage (0-100)."""
        if self.total_requests == 0:
            return 0.0
        return (self.hits / self.total_requests) * 100

    @property
    def avg_latency_ms(self) -> float:
        """Average latency in milliseconds."""
        if self.total_requests == 0:
            return 0.0
        return self.total_latency_ms / self.total_requests


class MetricsState(TypedDict):
    """Metrics state dictionary."""

    metrics: dict[str, LayerMetrics]
    overall: LayerMetrics


def create_metrics() -> MetricsState:
    """Create new metrics state."""
    return {
        "metrics": defaultdict(LayerMetrics),
        "overall": LayerMetrics(),
    }


def record_hit(state: MetricsState, layer: str, latency_ms: float = 0.0):
    """Record a cache hit."""
    state["metrics"][layer].hits += 1
    state["metrics"][layer].total_latency_ms += latency_ms
    state["overall"].hits += 1
    state["overall"].total_latency_ms += latency_ms


def record_miss(state: MetricsState, layer: str, latency_ms: float = 0.0):
    """Record a cache miss."""
    state["metrics"][layer].misses += 1
    state["metrics"][layer].total_latency_ms += latency_ms
    state["overall"].misses += 1
    state["overall"].total_latency_ms += latency_ms


def record_error(state: MetricsState, layer: str):
    """Record a cache error."""
    state["metrics"][layer].errors += 1
    state["overall"].errors += 1


def get_layer_metrics(state: MetricsState, layer: str) -> LayerMetrics:
    """Get metrics for a specific layer."""
    return state["metrics"][layer]


def get_overall_metrics(state: MetricsState) -> LayerMetrics:
    """Get overall metrics across all layers."""
    return state["overall"]


def get_all_metrics(state: MetricsState) -> dict[str, LayerMetrics]:
    """Get metrics for all layers."""
    return dict(state["metrics"])


def get_summary(state: MetricsState) -> dict[str, Any]:
    """Get metrics summary as a dictionary."""
    overall = state["overall"]
    summary: dict[str, Any] = {
        "overall": {
            "hits": overall.hits,
            "misses": overall.misses,
            "errors": overall.errors,
            "total_requests": overall.total_requests,
            "hit_rate": round(float(overall.hit_rate), 2),
            "avg_latency_ms": round(float(overall.avg_latency_ms), 2),
        },
        "layers": {},
    }

    for layer, metrics in state["metrics"].items():
        summary["layers"][layer] = {
            "hits": metrics.hits,
            "misses": metrics.misses,
            "errors": metrics.errors,
            "total_requests": metrics.total_requests,
            "hit_rate": round(float(metrics.hit_rate), 2),
            "avg_latency_ms": round(float(metrics.avg_latency_ms), 2),
        }

    return summary


def reset_metrics(state: MetricsState):
    """Reset all metrics."""
    state["metrics"].clear()
    state["overall"] = LayerMetrics()


# Backwards compatibility
CacheMetrics = MetricsState


def get_cache_metrics() -> MetricsState:
    """Create a new metrics state."""
    return create_metrics()


class CacheTimer:
    """
    Context manager for timing cache operations.

    Usage:
        with CacheTimer() as timer:
            result = cache.get(key)

        record_hit(metrics, "redis", timer.elapsed_ms)
    """

    def __init__(self):
        self.start_time: float | None = None
        self.end_time: float | None = None

    def __enter__(self):
        self.start_time = time.perf_counter()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.end_time = time.perf_counter()
        return False

    @property
    def elapsed_ms(self) -> float:
        """Elapsed time in milliseconds."""
        if self.start_time is None or self.end_time is None:
            return 0.0
        return (self.end_time - self.start_time) * 1000
