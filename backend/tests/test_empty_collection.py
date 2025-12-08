import pytest
from fastapi.testclient import TestClient


class TestEmptyCollectionGuards:
    """Test guard checks for empty collections"""

    @pytest.mark.usefixtures("db_session")
    def test_chat_with_empty_collection(self, client: TestClient, sample_agent_data, mocker):
        """Test chat when agent has no documents (empty collection)"""
        # Mock httpx to fail quickly instead of timing out
        mock_client = mocker.MagicMock()
        mock_client.post.side_effect = Exception("Connection failed")
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None
        mocker.patch("httpx.AsyncClient", return_value=mock_client)

        # Create agent without ingesting documents
        create_response = client.post("/api/v1/agents", json=sample_agent_data)
        agent_id = create_response.json()["id"]

        # Try to chat - should handle empty collection gracefully
        response = client.post(f"/api/v1/agents/{agent_id}/chat", json={"message": "What is the product?"})
        # Should return error or indicate no data
        assert response.status_code in [200, 400]
        if response.status_code == 200:
            data = response.json()
            # Check if it indicates no data available
            assert "success" in data

    @pytest.mark.usefixtures("mock_crawler_service", "db_session")
    def test_analytics_with_no_conversations(self, client: TestClient, sample_agent_data):
        """Test analytics endpoint when agent has no conversations"""
        create_response = client.post("/api/v1/agents", json=sample_agent_data)
        agent_id = create_response.json()["id"]

        # Get analytics without any chat history
        response = client.get(f"/api/v1/agents/{agent_id}/analytics")
        assert response.status_code == 200
        data = response.json()["data"]
        assert data["conversation_count"] == 0
        assert data["message_count"] == 0
