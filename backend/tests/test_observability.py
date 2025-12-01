"""
Tests for OpenTelemetry observability integration

Covers setup_observability() and record_rag_metrics() with OTEL enabled.
Tests use production-like scenarios via API endpoints to maximize coverage.
"""

import os
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from backend.api_server import app
from backend.observability import record_rag_metrics, setup_observability


class TestObservability:
    """Test OpenTelemetry observability features"""

    @pytest.mark.usefixtures("mock_crawler_service")
    def test_chat_with_observability_enabled(
        self, client: TestClient, sample_agent_data, sample_chat_request, monkeypatch
    ):
        """
        Test that chat endpoint records metrics when OTEL is enabled.

        This is a production-like integration test that exercises:
        - setup_observability() with OTEL_ENABLED=1
        - Instrument creation (histograms, counters)
        - record_rag_metrics() called from chat endpoint
        - Full attribute handling (agent_id, agent_name, model, provider, status, etc.)

        Coverage: Lines 63-111 (setup_observability) + 135-152 (record_rag_metrics)
        """
        # Enable observability via env vars
        monkeypatch.setenv("OPENTELEMETRY_ENABLED", "1")
        monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://mock-collector:4317")

        # Mock OTLP exporters and OTel SDK components to avoid real network calls
        mock_span_exporter = MagicMock()
        mock_metric_exporter = MagicMock()
        mock_meter = MagicMock()
        mock_histogram = MagicMock()
        mock_counter = MagicMock()

        # Configure mock meter to return mock instruments
        mock_meter.create_histogram.return_value = mock_histogram
        mock_meter.create_counter.return_value = mock_counter

        with (
            patch(
                "backend.observability.OTLPSpanExporter",
                return_value=mock_span_exporter,
            ),
            patch(
                "backend.observability.OTLPMetricExporter",
                return_value=mock_metric_exporter,
            ),
            patch("backend.observability.TracerProvider"),
            patch("backend.observability.MeterProvider"),
            patch("backend.observability.metrics.get_meter", return_value=mock_meter),
            patch("backend.observability.FastAPIInstrumentor") as mock_instrumentor,
            patch("backend.observability.HTTPXClientInstrumentor"),
        ):
            # Re-initialize observability with mocked components
            # Import fresh app instance
            setup_observability(app, service_name="test_rag_api")

            # Verify setup_observability created the instruments
            assert mock_meter.create_histogram.call_count >= 2  # latency + top1_score
            assert mock_meter.create_counter.call_count >= 2  # queries + tokens

            # Verify auto-instrumentation was attempted
            mock_instrumentor.instrument_app.assert_called_once_with(app)

            # Create agent through API (production scenario)
            create_response = client.post("/api/v1/agents", json=sample_agent_data)
            assert create_response.status_code == 200
            agent_id = create_response.json()["id"]

            # Send chat message (triggers record_rag_metrics)
            response = client.post(f"/api/v1/agents/{agent_id}/chat", json=sample_chat_request)

            assert response.status_code == 200
            data = response.json()
            assert data["success"] is True
            assert "answer" in data["data"]

            # Verify metrics were recorded (instruments called)
            # The histogram.record() and counter.add() should have been called
            assert mock_histogram.record.called, "Histogram record should be called"
            assert mock_counter.add.called, "Counter add should be called"

            # Verify attributes passed to metrics include agent_name, status, etc.
            # Check the last call to histogram.record for attribute structure
            last_histogram_call = mock_histogram.record.call_args
            if last_histogram_call:
                attrs = last_histogram_call[1].get("attributes", {})
                assert "agent_id" in attrs
                assert "agent_name" in attrs
                assert "model" in attrs
                assert "provider" in attrs
                assert "status" in attrs
                assert attrs["status"] == "success"

    @pytest.mark.usefixtures("mock_crawler_service")
    def test_chat_error_records_failure_metrics(self, client: TestClient, sample_agent_data, monkeypatch):
        """
        Test that failed chat attempts record metrics with status=error.

        This tests the error path in routes.py where record_rag_metrics
        is called with status='error' in the exception handler.
        """
        monkeypatch.setenv("OPENTELEMETRY_ENABLED", "1")
        monkeypatch.setenv("OTEL_EXPORTER_OTLP_ENDPOINT", "http://mock-collector:4317")

        mock_span_exporter = MagicMock()
        mock_metric_exporter = MagicMock()
        mock_meter = MagicMock()
        mock_histogram = MagicMock()
        mock_counter = MagicMock()

        mock_meter.create_histogram.return_value = mock_histogram
        mock_meter.create_counter.return_value = mock_counter

        with (
            patch(
                "backend.observability.OTLPSpanExporter",
                return_value=mock_span_exporter,
            ),
            patch(
                "backend.observability.OTLPMetricExporter",
                return_value=mock_metric_exporter,
            ),
            patch("backend.observability.TracerProvider"),
            patch("backend.observability.MeterProvider"),
            patch("backend.observability.metrics.get_meter", return_value=mock_meter),
            patch("backend.observability.FastAPIInstrumentor"),
            patch("backend.observability.HTTPXClientInstrumentor"),
        ):
            setup_observability()

            # Create agent
            create_response = client.post("/api/v1/agents", json=sample_agent_data)
            agent_id = create_response.json()["id"]

            # Force an error by mocking the query engine to raise
            with patch(
                "backend.routes.chat.QueryEngine.chat",
                side_effect=Exception("Test error"),
            ):
                response = client.post(
                    f"/api/v1/agents/{agent_id}/chat",
                    json={"message": "This will fail"},
                )

                # Should return 500 error
                assert response.status_code == 500

                # Verify error metrics were recorded
                assert mock_histogram.record.called
                assert mock_counter.add.called

                # Check that at least one call had status='error'
                error_recorded = False
                for call in mock_counter.add.call_args_list:
                    if call[1].get("attributes", {}).get("status") == "error":
                        error_recorded = True
                        # Also verify category is 'exception'
                        assert call[1]["attributes"].get("category") == "exception"
                        break

                assert error_recorded, "Should record metrics with status='error' on failure"

    @pytest.mark.usefixtures("mock_crawler_service")
    def test_observability_disabled_by_default(self, client: TestClient, sample_agent_data, sample_chat_request):
        """
        Test that observability is no-op when OPENTELEMETRY_ENABLED is not set.

        Verifies graceful degradation when OTEL is disabled (default state).
        """
        # Ensure OTEL is NOT enabled (should be default in test env)
        assert os.getenv("OPENTELEMETRY_ENABLED") not in {"1", "true", "yes", "on"}

        # Create agent and chat - should work fine without OTEL
        create_response = client.post("/api/v1/agents", json=sample_agent_data)
        assert create_response.status_code == 200
        agent_id = create_response.json()["id"]

        response = client.post(f"/api/v1/agents/{agent_id}/chat", json=sample_chat_request)
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True

        # Verify observability didn't interfere with normal operation
        assert "answer" in data["data"]
        assert "confidence" in data["data"]

    def test_record_rag_metrics_with_optional_params(self, monkeypatch):
        """
        Test record_rag_metrics with various optional parameters.

        Tests attribute handling including:
        - None values (should coerce to 'unknown' or 0)
        - Optional top1_score
        - Boolean refusal conversion to string
        """
        monkeypatch.setenv("OPENTELEMETRY_ENABLED", "1")

        mock_span_exporter = MagicMock()
        mock_metric_exporter = MagicMock()
        mock_meter = MagicMock()
        mock_histogram = MagicMock()
        mock_counter = MagicMock()

        mock_meter.create_histogram.return_value = mock_histogram
        mock_meter.create_counter.return_value = mock_counter

        with (
            patch(
                "backend.observability.OTLPSpanExporter",
                return_value=mock_span_exporter,
            ),
            patch(
                "backend.observability.OTLPMetricExporter",
                return_value=mock_metric_exporter,
            ),
            patch("backend.observability.TracerProvider"),
            patch("backend.observability.MeterProvider"),
            patch("backend.observability.metrics.get_meter", return_value=mock_meter),
            patch("backend.observability.FastAPIInstrumentor"),
            patch("backend.observability.HTTPXClientInstrumentor"),
        ):
            setup_observability()

            # Test with minimal params (None values)
            record_rag_metrics(
                agent_id="test-123",
                agent_name=None,  # Should become 'unknown'
                model="llama3.2:3b",
                provider=None,  # Should become 'unknown'
                processing_time_ms=150.5,
                refusal=False,
                tokens_used=200,
                top1_score=None,  # Optional, should not record
                category=None,  # Should become 'unknown'
                status="success",
            )

            # Verify histogram was called
            assert mock_histogram.record.called
            last_call = mock_histogram.record.call_args
            attrs = last_call[1].get("attributes", {})

            # Check None coercion
            assert attrs["agent_name"] == "unknown"
            assert attrs["provider"] == "unknown"
            assert attrs["category"] == "unknown"

            # Check boolean conversion
            assert attrs["refusal"] == "false"
            assert attrs["status"] == "success"

            # Test with all params including top1_score
            mock_histogram.reset_mock()
            record_rag_metrics(
                agent_id="test-456",
                agent_name="Test Agent",
                model="qwen2.5:0.5b",
                provider="ollama",
                processing_time_ms=200.0,
                refusal=True,  # Test refusal=True
                tokens_used=150,
                top1_score=0.95,  # Should record to histogram
                category="query",
                status="success",
            )

            # Verify top1_score histogram was recorded
            # Should have 2 histogram calls: latency + top1_score
            assert mock_histogram.record.call_count >= 2

            # Check refusal=True converts to "true"
            calls_with_refusal = [
                call
                for call in mock_histogram.record.call_args_list
                if call[1].get("attributes", {}).get("refusal") == "true"
            ]
            assert len(calls_with_refusal) > 0, "Should record refusal='true'"
