import pytest
from fastapi.testclient import TestClient


class TestErrorScenarios:
    """Test various error scenarios"""

    @pytest.mark.usefixtures("db_session")
    def test_chat_with_nonexistent_agent(self, client: TestClient):
        """Test chat with agent that doesn't exist"""
        response = client.post("/api/v1/agents/99999/chat", json={"message": "Hello"})
        assert response.status_code == 404

    @pytest.mark.usefixtures("db_session")
    def test_get_analytics_nonexistent_agent(self, client: TestClient):
        """Test analytics for agent that doesn't exist"""
        response = client.get("/api/v1/agents/99999/analytics")
        assert response.status_code == 404

    @pytest.mark.usefixtures("db_session")
    def test_delete_nonexistent_agent(self, client: TestClient):
        """Test deleting agent that doesn't exist"""
        response = client.delete("/api/v1/agents/99999")
        assert response.status_code == 404

    @pytest.mark.usefixtures("db_session")
    def test_create_agent_with_invalid_url(self, client: TestClient):
        """Test creating agent with invalid source URL"""
        agent_data = {"name": "Invalid URL Agent", "source_url": "not-a-valid-url"}
        response = client.post("/api/v1/agents", json=agent_data)
        # Should either validate or accept and fail during ingestion
        assert response.status_code in [200, 400, 422]
