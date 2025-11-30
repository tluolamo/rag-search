"""
Unit tests for QueryEngine token handling and context management.

Tests:
- Token estimation and context trimming
- Multi-turn conversation history management
- Query expansion with multiquery
- Neighbor augmentation edge cases
- Query rephrasing edge cases
"""

import uuid
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from backend.models import AgentDB, MessageDB


def _create_mock_query_with_metadata():
    """Create mock query function that returns docs with varied metadata."""

    def mock_query(**_kwargs):
        return {
            "documents": [
                [
                    "Primary chunk about features and capabilities.",
                    "Secondary chunk with detailed information.",
                    "Chunk without url/chunk_index metadata.",
                ]
            ],
            "metadatas": [
                [
                    {
                        "heading": "Features",
                        "url": "http://example.com/doc1",
                        "chunk_index": 5,
                    },
                    {
                        "heading": "Details",
                        "url": "http://example.com/doc2",
                        "chunk_index": 10,
                    },
                    {
                        "heading": "NoMetadata",
                        "url": None,
                        "chunk_index": None,
                    },
                ]
            ],
            "distances": [[0.3, 0.5, 0.7]],
        }

    return mock_query


def _get_neighbor_data_for_url(url: str, chunk_index: int) -> dict:
    """Get neighbor data for a specific URL and chunk index."""
    if url == "http://example.com/doc1" and chunk_index in [3, 4, 6, 7]:
        return {
            "documents": [f"Neighbor chunk at index {chunk_index}"],
            "metadatas": [
                {
                    "heading": f"Neighbor {chunk_index}",
                    "url": url,
                    "chunk_index": chunk_index,
                }
            ],
        }
    if url == "http://example.com/doc2" and chunk_index in [8, 9, 11, 12]:
        return {
            "documents": [f"Content neighbor at index {chunk_index}"],
            "metadatas": [
                {
                    "heading": f"Neighbor {chunk_index}",
                    "url": url,
                    "chunk_index": chunk_index,
                }
            ],
        }
    return {"documents": [], "metadatas": []}


def _create_mock_get_neighbors():
    """Create mock get function that returns neighbors with occasional failures."""
    get_call_count = [0]

    def mock_get(**_kwargs):
        get_call_count[0] += 1
        # Simulate occasional failures (every 3rd call fails)
        if get_call_count[0] % 3 == 0:
            msg = "Simulated collection.get() failure"
            raise RuntimeError(msg)

        where = _kwargs.get("where", {})
        url = where.get("url")
        chunk_index = where.get("chunk_index")
        return _get_neighbor_data_for_url(url, chunk_index)

    return mock_get, get_call_count


class TestQueryEngineTokenHandling:
    """Test QueryEngine token estimation and context trimming"""

    @pytest.mark.usefixtures("mock_crawler_service", "db_session")
    def test_chat_with_many_context_docs(self, client: TestClient, sample_agent_data):
        """Test chat that would retrieve many documents to exercise context trimming"""
        create_response = client.post("/api/v1/agents", json=sample_agent_data)
        agent_id = create_response.json()["id"]

        # Use a broad query that might match many documents
        # The QueryEngine should trim context to fit token window
        response = client.post(
            f"/api/v1/agents/{agent_id}/chat",
            json={
                "message": "Tell me everything about all the features and capabilities",
            },
        )

        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True

    @pytest.mark.usefixtures("mock_crawler_service")
    def test_chat_with_multi_turn_conversation_history(self, client: TestClient, sample_agent_data, db_session):
        """Test multi-turn conversation to exercise history management and token counting"""
        create_response = client.post("/api/v1/agents", json=sample_agent_data)
        agent_id = create_response.json()["id"]

        # Turn 1: Initial question
        response1 = client.post(f"/api/v1/agents/{agent_id}/chat", json={"message": "What is the product?"})
        assert response1.status_code == 200
        conv_id = response1.json()["data"]["conversation_id"]

        # Turn 2: Follow-up with context (tests history loading)
        response2 = client.post(
            f"/api/v1/agents/{agent_id}/chat",
            json={
                "message": "What features does it have?",
                "conversation_id": conv_id,
            },
        )
        assert response2.status_code == 200

        # Turn 3: Another follow-up (tests history accumulation)
        response3 = client.post(
            f"/api/v1/agents/{agent_id}/chat",
            json={
                "message": "How do I get started?",
                "conversation_id": conv_id,
            },
        )
        assert response3.status_code == 200

        # Turn 4: Reference previous context (tests query rephrasing with history)
        response4 = client.post(
            f"/api/v1/agents/{agent_id}/chat",
            json={
                "message": "Can you explain that in more detail?",
                "conversation_id": conv_id,
            },
        )
        assert response4.status_code == 200
        assert response4.json()["success"] is True

        # Verify conversation has multiple messages
        message_count = db_session.query(MessageDB).filter(MessageDB.conversation_id == conv_id).count()
        # Should have at least 8 messages (4 user + 4 assistant)
        assert message_count >= 8

    @pytest.mark.usefixtures("mock_crawler_service")
    def test_chat_with_multiquery_expansion(self, client: TestClient, sample_agent_data, db_session):
        """Test query expansion with multiquery_model to exercise _generate_query_rewrites"""

        # Create agent normally
        create_response = client.post("/api/v1/agents", json=sample_agent_data)
        assert create_response.status_code == 200
        agent_id = create_response.json()["id"]

        # Update agent config directly in DB to enable multiquery
        agent = db_session.query(AgentDB).filter(AgentDB.id == agent_id).first()
        agent.config = {
            "use_multiquery": True,
            "multiquery_model": "llama3.2:1b",
            "multiquery_rewrites": 2,
        }
        db_session.commit()

        # Query that would benefit from expansion
        response = client.post(
            f"/api/v1/agents/{agent_id}/chat",
            json={"message": "How does it work?"},
        )

        assert response.status_code == 200
        assert response.json()["success"] is True

    @pytest.mark.usefixtures("mock_crawler_service")
    def test_chat_with_neighbor_augmentation_edge_cases(self, client: TestClient, db_session):
        """
        Test neighbor augmentation with edge cases:
        - Missing metadata (url/chunk_index None)
        - JSON string metadata (media removed in text-only mode)
        - Collection.get() failures
        - Neighbor retrieval with metadata deserialization
        """

        # Create agent with neighbor augmentation enabled
        agent = AgentDB(
            id=str(uuid.uuid4()),
            name="Neighbor Edge Cases Agent",
            source_url="http://example.com/docs",
            config={
                "include_neighbors": True,
                "neighbor_window": 2,  # Include 2 chunks before/after
            },
        )
        db_session.add(agent)
        db_session.commit()

        # Create a sophisticated mock collection that simulates neighbor retrieval
        mock_collection = MagicMock()
        mock_collection.query = _create_mock_query_with_metadata()
        mock_get, get_call_count = _create_mock_get_neighbors()
        mock_collection.get = mock_get
        mock_collection.count = MagicMock(return_value=10)

        # Patch get_chroma to return our custom mock
        with patch("backend.query_engine.engine.get_chroma") as mock_get_chroma:
            mock_chroma = MagicMock()
            mock_chroma.get_collection.return_value = mock_collection
            mock_get_chroma.return_value = mock_chroma

            # Send query WITHOUT image/video keywords to trigger neighbor augmentation path
            response = client.post(
                f"/api/v1/agents/{agent.id}/chat",
                json={"message": "Tell me about the main features and capabilities"},
            )

            assert response.status_code == 200
            data = response.json()
            assert data["success"] is True
            assert "answer" in data["data"]

            # Verify neighbor retrieval was attempted (get was called)
            assert get_call_count[0] > 0, "Neighbor retrieval should have been attempted"
