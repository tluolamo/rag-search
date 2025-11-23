"""
Observability helper: OpenTelemetry setup and RAG metrics/tracing utilities.

Enabled when env OPENTELEMETRY_ENABLED=1 (or true/yes).
Exports OTLP to the endpoint in OTEL_EXPORTER_OTLP_ENDPOINT (default http://localhost:4317).
Falls back gracefully if OpenTelemetry packages are missing.
"""

from __future__ import annotations

import logging
import os
from typing import Any, TypedDict

logger = logging.getLogger(__name__)

_otel_ready = False

try:
    from opentelemetry import metrics, trace
    from opentelemetry.exporter.otlp.proto.grpc.metric_exporter import (
        OTLPMetricExporter,
    )
    from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
    from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
    from opentelemetry.instrumentation.httpx import HTTPXClientInstrumentor
    from opentelemetry.sdk.metrics import MeterProvider
    from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
    from opentelemetry.sdk.resources import Resource
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import BatchSpanProcessor

    _otel_ready = True
except Exception as _e:  # pragma: no cover
    logger.info("OpenTelemetry not available: %s", _e)


class _OtelState(TypedDict):
    """OpenTelemetry instruments state (private to this module)."""

    hist_latency: Any | None
    counter_queries: Any | None
    hist_retrieval_top1: Any | None
    counter_tokens_in: Any | None
    counter_tokens_out: Any | None


# Module-level state container (using TypedDict for type safety, dict mutation to avoid global keyword)
_otel_state: _OtelState = {
    "hist_latency": None,
    "counter_queries": None,
    "hist_retrieval_top1": None,
    "counter_tokens_in": None,
    "counter_tokens_out": None,
}


def _is_enabled() -> bool:
    return os.getenv("OPENTELEMETRY_ENABLED", "").lower() in {"1", "true", "yes", "on"}


def setup_observability(app=None, service_name: str = "rag_api") -> None:
    """Initialize OpenTelemetry tracing + metrics if enabled.

    - Traces exporter: OTLP gRPC to OTEL_EXPORTER_OTLP_ENDPOINT (default http://localhost:4317)
    - Metrics exporter: OTLP gRPC (exported to Collector which can expose Prometheus scrape)
    - FastAPI + httpx instrumentation
    """
    if not _otel_ready:
        return
    if not _is_enabled():
        return

    endpoint = os.getenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://localhost:4317")
    resource = Resource.create({"service.name": service_name})

    # Tracing
    tracer_provider = TracerProvider(resource=resource)
    span_exporter = OTLPSpanExporter(endpoint=endpoint, insecure=True)
    tracer_provider.add_span_processor(BatchSpanProcessor(span_exporter))
    trace.set_tracer_provider(tracer_provider)

    # Metrics
    metric_exporter = OTLPMetricExporter(endpoint=endpoint, insecure=True)
    reader = PeriodicExportingMetricReader(metric_exporter)
    meter_provider = MeterProvider(resource=resource, metric_readers=[reader])
    metrics.set_meter_provider(meter_provider)
    meter = metrics.get_meter(service_name)

    # Instruments
    _otel_state["hist_latency"] = meter.create_histogram(
        name="rag_query_latency_ms",
        description="End-to-end RAG query latency in milliseconds",
        unit="ms",
    )
    _otel_state["counter_queries"] = meter.create_counter(
        name="rag_query_total",
        description="Total RAG queries",
    )
    _otel_state["hist_retrieval_top1"] = meter.create_histogram(
        name="rag_retrieval_top1_score",
        description="Top-1 retrieval score",
        unit="1",
    )
    _otel_state["counter_tokens_in"] = meter.create_counter(
        name="rag_tokens_in_total",
        description="Total prompt tokens sent to LLM",
    )
    _otel_state["counter_tokens_out"] = meter.create_counter(
        name="rag_tokens_out_total",
        description="Total completion tokens returned by LLM",
    )

    # Auto-instrumentation
    try:
        if app is not None:
            FastAPIInstrumentor.instrument_app(app)
        HTTPXClientInstrumentor().instrument()
    except Exception as e:  # pragma: no cover
        logger.info("OTel auto-instrumentation warning: %s", e)

    logger.info("OpenTelemetry initialized: endpoint=%s", endpoint)


def _record_histogram(instrument: Any | None, value: float, attrs: dict) -> None:
    """Record histogram value if instrument is available."""
    if instrument is not None:
        instrument.record(value, attributes=attrs)


def _add_counter(instrument: Any | None, value: int, attrs: dict) -> None:
    """Add to counter if instrument is available."""
    if instrument is not None:
        instrument.add(value, attributes=attrs)


def record_rag_metrics(
    *,
    agent_id: str,
    agent_name: str | None = None,
    model: str,
    provider: str | None,
    processing_time_ms: float,
    refusal: bool,
    tokens_used: int,
    top1_score: float | None = None,
    category: str | None = None,
    status: str = "success",
) -> None:
    """Record key RAG metrics if OpenTelemetry is active.

    Always safe to call; becomes a no-op if OTEL is disabled/missing.
    """
    if not _otel_ready or not _is_enabled():
        return

    attrs = {
        "agent_id": agent_id,
        "agent_name": (agent_name or "unknown"),
        "model": model or "unknown",
        "provider": provider or "unknown",
        "category": category or "unknown",
        "refusal": str(bool(refusal)).lower(),
        "status": (status or "unknown"),
    }

    try:
        _record_histogram(_otel_state["hist_latency"], processing_time_ms or 0.0, attrs)
        _add_counter(_otel_state["counter_queries"], 1, attrs)
        if top1_score is not None:
            _record_histogram(_otel_state["hist_retrieval_top1"], top1_score, attrs)
        _add_counter(_otel_state["counter_tokens_in"], tokens_used or 0, attrs)
    except Exception as e:  # pragma: no cover
        logger.debug("record_rag_metrics failed: %s", e)
