"""
Unit tests for QueryEngine via API (real engine paths).

Tests the real QueryEngine code path by calling API without mock_query_engine:
- ChromaDB is mocked (no network calls)
- LiteLLM is mocked (no network calls to Ollama/OpenAI/etc)
- Database uses in-memory SQLite (no network calls)
- Crawler service is mocked (no network calls)

Safe to run in CI/CD without network access.
"""

import logging

import pytest
from fastapi.testclient import TestClient

logger = logging.getLogger(__name__)


class TestQueryEngineViaAPI:
    """Test QueryEngine paths by calling API without mock_query_engine."""

    @pytest.mark.usefixtures("mock_crawler_service", "db_session")
    def test_chat_no_mock_exercises_real_engine(self, client: TestClient, sample_agent_data):
        """Test chat without mock_query_engine to exercise real QueryEngine code"""
        # Create agent
        create_response = client.post("/api/v1/agents", json=sample_agent_data)
        agent_id = create_response.json()["id"]

        # Call chat WITHOUT mock_query_engine fixture
        # Module-level chromadb mock allows QueryEngine to initialize
        response = client.post(
            f"/api/v1/agents/{agent_id}/chat",
            json={"message": "What is this documentation about?"},
        )

        # Debug: log response if it fails
        if response.status_code != 200:
            logger.error(f"Response status: {response.status_code}")
            logger.error(f"Response body: {response.text}")

        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        # QueryEngine should have been called
        assert "data" in data
