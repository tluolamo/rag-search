"""
Unit tests for QueryEngine optional features.

Tests features that are disabled by default but can be enabled via agent config:
- neighbor_window (chunk context expansion)
- enable_input_normalization (grammar/typo correction)
- can_answer_check (out-of-domain gating)
- system_prompt (custom prompts)
- History summarization for long conversations
- Query rephrasing with context
"""

import uuid
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from backend.models import AgentDB, ConversationDB, MessageDB


# Mock response classes for gating tests
class MockChoice:
    def __init__(self, content):
        self.message = MagicMock()
        self.message.content = content


class MockUsage:
    def __init__(self):
        self.completion_tokens = 150
        self.prompt_tokens = 100
        self.total_tokens = 250


class MockResponse:
    def __init__(self, content):
        self.choices = [MockChoice(content)]
        self.usage = MockUsage()


class MockResponseNo:
    def __init__(self):
        self.choices = [
            type(
                "obj",
                (object,),
                {"message": type("obj", (object,), {"content": "NO"})()},
            )
        ]


def _create_mock_acompletion_no():
    """Create mock acompletion function that returns NO for gate checks."""

    async def mock_acompletion_no(*_args, **_kwargs):
        messages = _kwargs.get("messages", [])
        if messages and "Answer strictly with YES or NO" in str(messages):
            return MockResponseNo()
        return MockResponse("Generated answer")

    return mock_acompletion_no


def _create_conversation_with_summary(db_session, agent_id: str) -> str:
    """Create conversation with system summary and 6 messages."""
    conversation_id = str(uuid.uuid4())
    conversation = ConversationDB(id=conversation_id, agent_id=agent_id)
    db_session.add(conversation)
    db_session.commit()

    # Add system summary
    system_summary = MessageDB(
        id=str(uuid.uuid4()),
        conversation_id=conversation_id,
        role="system",
        content="Previous conversation summary: User asked about features A, B, and C. Assistant explained each.",
        meta_data={},
    )
    db_session.add(system_summary)

    # Add 3 Q&A pairs
    for i in range(3):
        msg_user = MessageDB(
            id=str(uuid.uuid4()),
            conversation_id=conversation_id,
            role="user",
            content=f"Question {i}: Tell me about feature {chr(65 + i)}?",
            meta_data={},
        )
        msg_asst = MessageDB(
            id=str(uuid.uuid4()),
            conversation_id=conversation_id,
            role="assistant",
            content=f"Answer {i}: Feature {chr(65 + i)} provides functionality X.",
            meta_data={"confidence": 0.9},
        )
        db_session.add_all([msg_user, msg_asst])
    db_session.commit()
    return conversation_id


def _create_simple_conversation(db_session, agent_id: str, question: str, answer: str) -> str:
    """Create conversation with one Q&A pair."""
    conversation_id = str(uuid.uuid4())
    conversation = ConversationDB(id=conversation_id, agent_id=agent_id)
    db_session.add(conversation)

    msg_user = MessageDB(
        id=str(uuid.uuid4()),
        conversation_id=conversation_id,
        role="user",
        content=question,
        meta_data={},
    )
    msg_asst = MessageDB(
        id=str(uuid.uuid4()),
        conversation_id=conversation_id,
        role="assistant",
        content=answer,
        meta_data={},
    )
    db_session.add_all([msg_user, msg_asst])
    db_session.commit()
    return conversation_id


class TestQueryEngineFeatures:
    """Test QueryEngine optional features via agent configuration."""

    @pytest.mark.usefixtures("mock_crawler_service")
    def test_chat_with_neighbor_augmentation(self, client: TestClient, db_session):
        """Test chat with neighbor chunk augmentation enabled"""

        # Create agent with neighbor augmentation enabled
        agent = AgentDB(
            id=str(uuid.uuid4()),
            name="Neighbor Test Agent",
            source_url="http://example.com/docs",
            config={
                "include_neighbors": True,
                "neighbor_window": 2,  # Include 2 chunks before/after
            },
        )
        db_session.add(agent)
        db_session.commit()

        # Chat should exercise neighbor augmentation code
        response = client.post(
            f"/api/v1/agents/{agent.id}/chat",
            json={"message": "Tell me about the features"},
        )

        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert "answer" in data["data"]

    @pytest.mark.usefixtures("mock_crawler_service")
    def test_chat_with_input_normalization(self, client: TestClient, db_session):
        """Test chat with input normalization enabled (fixes typos/grammar)"""

        # Create agent with input normalization enabled
        agent = AgentDB(
            id=str(uuid.uuid4()),
            name="Normalization Test Agent",
            source_url="http://example.com/docs",
            config={
                "enable_input_normalization": True,
            },
        )
        db_session.add(agent)
        db_session.commit()

        # Use a query with poor grammar/typos
        response = client.post(
            f"/api/v1/agents/{agent.id}/chat",
            json={"message": "wat can u tel me bout the featurs?"},
        )

        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert "answer" in data["data"]

    @pytest.mark.usefixtures("mock_crawler_service")
    def test_chat_with_can_answer_check_yes(self, client: TestClient, db_session):
        """Test chat with can-answer gating enabled - gate returns YES (allows answer)"""

        # Create agent with can-answer check enabled
        agent = AgentDB(
            id=str(uuid.uuid4()),
            name="Gating Test Agent",
            source_url="http://example.com/docs",
            config={
                "can_answer_check": True,
                "min_confidence_to_answer": 0.5,
            },
        )
        db_session.add(agent)
        db_session.commit()

        # Gate returns YES - should allow answer
        response = client.post(
            f"/api/v1/agents/{agent.id}/chat",
            json={"message": "What can you tell me about this?"},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        # With YES, should get a real answer (not refusal)
        assert "knowledge domain" not in data["data"]["answer"].lower()

    @pytest.mark.usefixtures("mock_crawler_service")
    def test_chat_with_can_answer_check_no(self, client: TestClient, db_session):
        """Test chat with can-answer gating enabled - gate returns NO (refuses answer)"""

        # Create agent with can-answer check enabled
        agent = AgentDB(
            id=str(uuid.uuid4()),
            name="Gating Test Agent",
            source_url="http://example.com/docs",
            config={
                "can_answer_check": True,
                "min_confidence_to_answer": 0.5,
            },
        )
        db_session.add(agent)
        db_session.commit()

        mock_acompletion_no = _create_mock_acompletion_no()

        with patch("backend.query_engine.answer_gate.acompletion", side_effect=mock_acompletion_no):
            response = client.post(
                f"/api/v1/agents/{agent.id}/chat",
                json={"message": "Tell me about something unrelated"},
            )
            assert response.status_code == 200
            data = response.json()
            assert data["success"] is True
            # With NO, should get refusal
            assert "knowledge domain" in data["data"]["answer"].lower()
            assert data["metadata"]["tokens_used"] == 0

    @pytest.mark.usefixtures("mock_crawler_service")
    def test_chat_with_can_answer_check_exception(self, client: TestClient, db_session):
        """Test chat with can-answer gating - gate raises exception (fails open)"""
        agent = AgentDB(
            id=str(uuid.uuid4()),
            name="Gating Test Agent",
            source_url="http://example.com/docs",
            config={"can_answer_check": True, "min_confidence_to_answer": 0.5},
        )
        db_session.add(agent)
        db_session.commit()

        async def mock_acompletion_exception(*_args, **_kwargs):
            messages = _kwargs.get("messages", [])
            if messages and "Answer strictly with YES or NO" in str(messages):
                raise Exception("LLM timeout")  # noqa: TRY002, TRY003
            return MockResponse("Generated answer despite gate failure")

        with patch("backend.query_engine.answer_gate.acompletion", side_effect=mock_acompletion_exception):
            response = client.post(f"/api/v1/agents/{agent.id}/chat", json={"message": "Question when gate fails"})
            assert response.status_code == 200
            data = response.json()
            assert data["success"] is True
            assert "knowledge domain" not in data["data"]["answer"].lower()

    @pytest.mark.usefixtures("mock_crawler_service")
    def test_chat_with_custom_system_prompt(self, client: TestClient, db_session):
        """Test chat with custom system prompt"""

        custom_prompt = """You are a helpful assistant specializing in documentation.

Context: {context}

Question: {query}

Answer:"""

        # Create agent with custom system prompt
        agent = AgentDB(
            id=str(uuid.uuid4()),
            name="Custom Prompt Agent",
            source_url="http://example.com/docs",
            config={
                "system_prompt": custom_prompt,
            },
        )
        db_session.add(agent)
        db_session.commit()

        # Should use custom prompt instead of default
        response = client.post(
            f"/api/v1/agents/{agent.id}/chat",
            json={"message": "What are the main features?"},
        )

        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert "answer" in data["data"]

    @pytest.mark.usefixtures("mock_crawler_service")
    def test_chat_with_very_long_history_triggers_summarization(self, client: TestClient, db_session):
        """Test chat with 60+ messages to trigger history summarization"""

        # Create agent
        agent = AgentDB(
            id=str(uuid.uuid4()),
            name="Summarization Test Agent",
            source_url="http://example.com/docs",
        )
        db_session.add(agent)
        db_session.commit()

        # Create conversation with 60 messages (30 Q&A pairs)
        # This should trigger summarization (threshold is 50 messages)
        conversation_id = str(uuid.uuid4())
        conversation = ConversationDB(id=conversation_id, agent_id=agent.id)
        db_session.add(conversation)
        db_session.commit()

        # Add 30 Q&A pairs (60 messages total) - exceeds threshold of 50
        for i in range(30):
            msg_user = MessageDB(
                id=str(uuid.uuid4()),
                conversation_id=conversation_id,
                role="user",
                content=f"Question {i}: What about feature {i}?",
                meta_data={},
            )
            msg_asst = MessageDB(
                id=str(uuid.uuid4()),
                conversation_id=conversation_id,
                role="assistant",
                content=f"Answer {i}: Feature {i} provides capability X. " * 5,
                meta_data={"confidence": 0.8},
            )
            db_session.add_all([msg_user, msg_asst])
        db_session.commit()

        # This new message should trigger summarization in background
        response = client.post(
            f"/api/v1/agents/{agent.id}/chat",
            json={
                "message": "Can you summarize what we discussed?",
                "conversation_id": conversation_id,
            },
        )

        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert "answer" in data["data"]

    @pytest.mark.usefixtures("mock_crawler_service")
    def test_chat_with_context_dependent_question_rephrasing(self, client: TestClient, db_session):
        """Test question rephrasing for context-dependent questions"""

        # Create agent
        agent = AgentDB(
            id=str(uuid.uuid4()),
            name="Rephrasing Test Agent",
            source_url="http://example.com/docs",
        )
        db_session.add(agent)
        db_session.commit()

        # Create conversation with initial context
        conversation_id = str(uuid.uuid4())
        conversation = ConversationDB(id=conversation_id, agent_id=agent.id)
        db_session.add(conversation)
        db_session.commit()

        # Add initial Q&A to establish context
        msg_user = MessageDB(
            id=str(uuid.uuid4()),
            conversation_id=conversation_id,
            role="user",
            content="What are the main features of the platform?",
            meta_data={},
        )
        msg_asst = MessageDB(
            id=str(uuid.uuid4()),
            conversation_id=conversation_id,
            role="assistant",
            content="The platform has three main features: Real-time Analytics, Workflows, Integrations.",
            meta_data={"confidence": 0.9},
        )
        db_session.add_all([msg_user, msg_asst])
        db_session.commit()

        # Now ask a context-dependent question that needs rephrasing
        # "Tell me more about the first one" should be rephrased to reference Real-time Analytics
        response = client.post(
            f"/api/v1/agents/{agent.id}/chat",
            json={
                "message": "Tell me more about the first one",
                "conversation_id": conversation_id,
            },
        )

        assert response.status_code == 200
        data = response.json()
        assert data["success"] is True
        assert "answer" in data["data"]
        # The answer should be about Real-time Analytics (due to rephrasing)
