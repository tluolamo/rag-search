import uuid

import pytest
from fastapi.testclient import TestClient

from backend.models import ConversationDB, MessageDB


class TestAgentCRUD:
    """Test agent CRUD operations"""

    @pytest.mark.usefixtures("mock_crawler_service")
    def test_create_agent_success(self, client: TestClient, sample_agent_data):
        """Test successful agent creation"""
        response = client.post("/api/v1/agents", json=sample_agent_data)
        assert response.status_code == 200
        data = response.json()
        assert data["name"] == sample_agent_data["name"]
        assert data["description"] == sample_agent_data["description"]
        assert data["source_url"] == sample_agent_data["source_url"]
        assert "id" in data
        assert "created_at" in data

    @pytest.mark.usefixtures("mock_crawler_service")
    def test_create_agent_minimal_data(self, client: TestClient):
        """Test agent creation with minimal required fields"""
        minimal_data = {
            "name": "Minimal Agent",
            "source_url": "http://example.com",
        }
        response = client.post("/api/v1/agents", json=minimal_data)
        assert response.status_code == 200
        data = response.json()
        assert data["name"] == "Minimal Agent"
        assert data["description"] is None

    def test_create_agent_crawler_failure(self, client: TestClient, sample_agent_data, mocker):
        """Test agent creation succeeds even if crawler fails"""
        # Mock httpx to raise exception (simulating network failure)
        mock_client = mocker.MagicMock()
        mock_client.post.side_effect = Exception("Connection failed")
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None
        mocker.patch("httpx.AsyncClient", return_value=mock_client)

        response = client.post("/api/v1/agents", json=sample_agent_data)
        # Agent should still be created despite crawler failure
        assert response.status_code == 200
        data = response.json()
        assert "id" in data

    def test_list_agents_empty(self, client: TestClient):
        """Test listing agents when none exist"""
        response = client.get("/api/v1/agents")
        assert response.status_code == 200
        assert response.json() == []

    @pytest.mark.usefixtures("mock_crawler_service")
    def test_list_agents_with_data(self, client: TestClient, sample_agent_data):
        """Test listing agents returns all agents"""
        # Create multiple agents
        client.post("/api/v1/agents", json=sample_agent_data)
        client.post(
            "/api/v1/agents",
            json={**sample_agent_data, "name": "Second Agent"},
        )

        response = client.get("/api/v1/agents")
        assert response.status_code == 200
        agents = response.json()
        assert len(agents) == 2
        assert agents[0]["name"] in ["Test Agent", "Second Agent"]

    @pytest.mark.usefixtures("mock_crawler_service")
    def test_list_agents_ordered_by_created_at(self, client: TestClient, sample_agent_data):
        """Test agents are ordered by creation date (newest first)"""
        # Create agents
        client.post("/api/v1/agents", json={**sample_agent_data, "name": "First"})
        client.post("/api/v1/agents", json={**sample_agent_data, "name": "Second"})

        response = client.get("/api/v1/agents")
        agents = response.json()

        # Newest should be first
        assert agents[0]["name"] == "Second"
        assert agents[1]["name"] == "First"

    @pytest.mark.usefixtures("mock_crawler_service")
    def test_get_agent_success(self, client: TestClient, sample_agent_data):
        """Test retrieving a specific agent"""
        create_response = client.post("/api/v1/agents", json=sample_agent_data)
        agent_id = create_response.json()["id"]

        response = client.get(f"/api/v1/agents/{agent_id}")
        assert response.status_code == 200
        data = response.json()
        assert data["id"] == agent_id
        assert data["name"] == sample_agent_data["name"]

    def test_get_agent_not_found(self, client: TestClient):
        """Test retrieving non-existent agent returns 404"""
        fake_id = str(uuid.uuid4())
        response = client.get(f"/api/v1/agents/{fake_id}")
        assert response.status_code == 404
        data = response.json()
        assert data["success"] is False
        assert "error" in data

    @pytest.mark.usefixtures("mock_crawler_service", "mock_vector_store")
    def test_delete_agent_success(self, client: TestClient, sample_agent_data):
        """Test successful agent deletion"""
        create_response = client.post("/api/v1/agents", json=sample_agent_data)
        agent_id = create_response.json()["id"]

        response = client.delete(f"/api/v1/agents/{agent_id}")
        assert response.status_code == 200
        assert response.json()["success"] is True

        # Verify agent is deleted
        get_response = client.get(f"/api/v1/agents/{agent_id}")
        assert get_response.status_code == 404

    def test_delete_agent_not_found(self, client: TestClient):
        """Test deleting non-existent agent returns 404"""
        fake_id = str(uuid.uuid4())
        response = client.delete(f"/api/v1/agents/{fake_id}")
        assert response.status_code == 404

    @pytest.mark.usefixtures("mock_crawler_service", "mock_vector_store")
    def test_delete_agent_with_conversations(self, client: TestClient, sample_agent_data, db_session):
        """Test deleting agent also deletes conversations and messages"""
        # Create agent
        create_response = client.post("/api/v1/agents", json=sample_agent_data)
        agent_id = create_response.json()["id"]

        # Add conversation and messages
        conversation = ConversationDB(id=str(uuid.uuid4()), agent_id=agent_id)
        db_session.add(conversation)
        db_session.commit()

        message = MessageDB(
            id=str(uuid.uuid4()),
            conversation_id=conversation.id,
            role="user",
            content="Test message",
            meta_data={},
        )
        db_session.add(message)
        db_session.commit()

        # Delete agent
        response = client.delete(f"/api/v1/agents/{agent_id}")
        assert response.status_code == 200

        # Verify cleanup
        assert db_session.query(ConversationDB).filter(ConversationDB.agent_id == agent_id).count() == 0
        assert db_session.query(MessageDB).filter(MessageDB.conversation_id == conversation.id).count() == 0

    @pytest.mark.usefixtures("mock_crawler_service")
    def test_delete_agent_vector_store_cleanup(self, client: TestClient, sample_agent_data, mock_vector_store):
        """Test deleting agent attempts to clean up vector store"""
        create_response = client.post("/api/v1/agents", json=sample_agent_data)
        agent_id = create_response.json()["id"]

        response = client.delete(f"/api/v1/agents/{agent_id}")
        assert response.status_code == 200

        # Verify delete was called
        mock_vector_store["delete"].assert_called_once_with(f"agent_{agent_id}")


class TestAgentConfigVariations:
    """Test agent creation with different config variations"""

    @pytest.mark.usefixtures("mock_crawler_service", "db_session")
    def test_create_agent_with_minimal_config(self, client: TestClient):
        """Test creating agent with no extra config"""
        agent_data = {"name": "Minimal Agent", "source_url": "https://example.com"}
        response = client.post("/api/v1/agents", json=agent_data)
        assert response.status_code == 200
        data = response.json()
        assert data["name"] == "Minimal Agent"
