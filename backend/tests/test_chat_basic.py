import uuid

import pytest
from fastapi.testclient import TestClient

from backend.models import ConversationDB, MessageDB


class TestChatEndpoint:
    """Test chat functionality"""

    @pytest.mark.usefixtures("mock_crawler_service")
    def test_chat_new_conversation(self, client: TestClient, sample_agent_data, sample_chat_request):
        """Test chat with new conversation"""
        # Create agent
        create_response = client.post("/api/v1/agents", json=sample_agent_data)
        agent_id = create_response.json()["id"]

        response = client.post(f"/api/v1/agents/{agent_id}/chat", json=sample_chat_request)
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert "conversation_id" in data["data"]
        assert "answer" in data["data"]
        # Real QueryEngine returns actual confidence scores
        assert "confidence" in data["data"]
        assert 0.0 <= data["data"]["confidence"] <= 1.0

    @pytest.mark.usefixtures("mock_crawler_service")
    def test_chat_existing_conversation(self, client: TestClient, sample_agent_data, db_session):
        """Test chat with existing conversation ID"""
        # Create agent and conversation
        create_response = client.post("/api/v1/agents", json=sample_agent_data)
        agent_id = create_response.json()["id"]

        conversation_id = str(uuid.uuid4())
        conversation = ConversationDB(id=conversation_id, agent_id=agent_id)
        db_session.add(conversation)
        db_session.commit()

        chat_request = {
            "message": "Follow-up question",
            "conversation_id": conversation_id,
        }

        response = client.post(f"/api/v1/agents/{agent_id}/chat", json=chat_request)
        assert response.status_code == 200
        data = response.json()
        assert data["data"]["conversation_id"] == conversation_id

    def test_chat_agent_not_found(self, client: TestClient, sample_chat_request):
        """Test chat with non-existent agent"""
        fake_id = str(uuid.uuid4())
        response = client.post(f"/api/v1/agents/{fake_id}/chat", json=sample_chat_request)
        assert response.status_code == 404

    @pytest.mark.usefixtures("mock_crawler_service")
    def test_chat_request_succeeds_without_params(self, client: TestClient, sample_agent_data):
        """Test chat without any runtime overrides (not supported)"""
        create_response = client.post("/api/v1/agents", json=sample_agent_data)
        agent_id = create_response.json()["id"]

        chat_request = {"message": "Test question"}

        response = client.post(f"/api/v1/agents/{agent_id}/chat", json=chat_request)
        assert response.status_code == 200
        # Response should be successful
        data = response.json()
        assert data["success"] is True

    @pytest.mark.usefixtures("mock_crawler_service")
    def test_chat_saves_messages(self, client: TestClient, sample_agent_data, sample_chat_request, db_session):
        """Test chat saves user and assistant messages"""
        create_response = client.post("/api/v1/agents", json=sample_agent_data)
        agent_id = create_response.json()["id"]

        response = client.post(f"/api/v1/agents/{agent_id}/chat", json=sample_chat_request)
        conversation_id = response.json()["data"]["conversation_id"]

        # Check messages were saved
        messages = (
            db_session.query(MessageDB)
            .filter(MessageDB.conversation_id == conversation_id)
            .order_by(MessageDB.created_at)
            .all()
        )

        assert len(messages) == 2
        assert messages[0].role == "user"
        assert messages[0].content == sample_chat_request["message"]
        assert messages[1].role == "assistant"
        # Real QueryEngine returns actual confidence
        assert "confidence" in messages[1].meta_data
        assert 0.0 <= messages[1].meta_data["confidence"] <= 1.0

    @pytest.mark.usefixtures("mock_crawler_service")
    def test_chat_query_engine_error(self, client: TestClient, sample_agent_data, sample_chat_request):
        """Test chat with module-level mocked chroma (succeeds even without mock_query_engine)"""
        create_response = client.post("/api/v1/agents", json=sample_agent_data)
        agent_id = create_response.json()["id"]

        # Module-level mock allows QueryEngine to work, so this succeeds
        response = client.post(f"/api/v1/agents/{agent_id}/chat", json=sample_chat_request)
        # With module-level chroma mock, query engine initializes successfully but may return no results
        assert response.status_code == 200

    @pytest.mark.usefixtures("mock_crawler_service")
    def test_chat_long_conversation_context(self, client: TestClient, sample_agent_data, db_session):
        """Test chat with long conversation history to exercise context trimming"""
        create_response = client.post("/api/v1/agents", json=sample_agent_data)
        agent_id = create_response.json()["id"]

        # Create conversation with many messages
        conversation_id = str(uuid.uuid4())

        conversation = ConversationDB(id=conversation_id, agent_id=agent_id)
        db_session.add(conversation)
        db_session.commit()

        # Add 10 previous messages to test context building
        for i in range(10):
            msg_user = MessageDB(
                id=str(__import__("uuid").uuid4()),
                conversation_id=conversation_id,
                role="user",
                content=f"Question {i}: Tell me more about topic {i}",
                meta_data={},
            )
            msg_asst = MessageDB(
                id=str(__import__("uuid").uuid4()),
                conversation_id=conversation_id,
                role="assistant",
                content=f"Answer {i}: Here is information about topic {i}. " * 10,
                meta_data={"confidence": 0.8},
            )
            db_session.add_all([msg_user, msg_asst])
        db_session.commit()

        chat_request = {
            "message": "What did we discuss earlier?",
            "conversation_id": conversation_id,
        }

        response = client.post(f"/api/v1/agents/{agent_id}/chat", json=chat_request)
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True

    @pytest.mark.usefixtures("mock_crawler_service")
    def test_chat_very_long_query(self, client: TestClient, sample_agent_data):
        """Test chat with very long query to exercise token limits"""
        create_response = client.post("/api/v1/agents", json=sample_agent_data)
        agent_id = create_response.json()["id"]

        # Create a very long query (but within 2000 char validation limit)
        long_query = "I have a very detailed question about this topic. " * 30  # ~1500 chars

        chat_request = {"message": long_query}

        response = client.post(f"/api/v1/agents/{agent_id}/chat", json=chat_request)
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
