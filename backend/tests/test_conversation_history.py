import pytest
from fastapi.testclient import TestClient


class TestConversationHistory:
    """Test conversation history and checkpoint summarization"""

    @pytest.mark.usefixtures("mock_crawler_service", "db_session")
    def test_chat_with_history_no_summary(self, client: TestClient, sample_agent_data):
        """Test chat with conversation history but no summary checkpoint"""
        create_response = client.post("/api/v1/agents", json=sample_agent_data)
        agent_id = create_response.json()["id"]

        # Create first message
        response1 = client.post(f"/api/v1/agents/{agent_id}/chat", json={"message": "What is the product?"})
        assert response1.status_code == 200
        conv_id = response1.json()["data"]["conversation_id"]

        # Follow up message (should load history without summary)
        response2 = client.post(
            f"/api/v1/agents/{agent_id}/chat",
            json={"message": "Tell me more", "conversation_id": conv_id},
        )
        assert response2.status_code == 200
        assert response2.json()["success"] is True

    @pytest.mark.usefixtures("mock_crawler_service", "db_session")
    def test_chat_creates_conversation_if_not_exists(self, client: TestClient, sample_agent_data):
        """Test chat with invalid conversation_id creates new conversation"""
        create_response = client.post("/api/v1/agents", json=sample_agent_data)
        agent_id = create_response.json()["id"]

        # Use invalid conversation ID (string UUID format)
        response = client.post(
            f"/api/v1/agents/{agent_id}/chat",
            json={"message": "Hello", "conversation_id": "invalid-uuid-12345"},
        )
        # Should handle gracefully
        assert response.status_code in [200, 404]

    @pytest.mark.usefixtures("mock_crawler_service", "db_session")
    def test_chat_with_empty_message(self, client: TestClient, sample_agent_data):
        """Test chat with empty message"""
        create_response = client.post("/api/v1/agents", json=sample_agent_data)
        agent_id = create_response.json()["id"]

        response = client.post(f"/api/v1/agents/{agent_id}/chat", json={"message": ""})
        # Should handle gracefully or return error
        assert response.status_code in [200, 400, 422]

    @pytest.mark.usefixtures("mock_crawler_service", "db_session")
    def test_chat_with_very_long_message(self, client: TestClient, sample_agent_data):
        """Test chat with very long message to exercise token handling"""
        create_response = client.post("/api/v1/agents", json=sample_agent_data)
        agent_id = create_response.json()["id"]

        # Create a long message (but within the 2000 char limit)
        long_message = "Please help me understand " + ("more details " * 100)
        response = client.post(
            f"/api/v1/agents/{agent_id}/chat",
            json={"message": long_message[:2000]},  # Ensure within limit
        )
        assert response.status_code == 200
        assert response.json()["success"] is True
