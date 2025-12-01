import asyncio
import time
import uuid
from datetime import UTC, datetime

import pytest

from backend.config import get_settings
from backend.models import ConversationSummaryDB, MessageDB
from backend.query_engine.history_manager import ConversationHistoryManager


class TestHistoryManager:
    """Test ConversationHistoryManager public methods"""

    def test_manage_history_disabled(self):
        """Test that manage_history returns unchanged history when disabled"""

        async def run_test():
            s = get_settings()
            history_mgr = ConversationHistoryManager(
                llm_model=s.DEFAULT_LLM_MODEL,
                enable_conversation_history=False,  # Disabled
                model_context_windows=s.MODEL_CONTEXT_WINDOWS,
                default_context_window=s.default_context_window,
            )

            conversation_history = [
                {"role": "user", "content": "Question 1"},
                {"role": "assistant", "content": "Answer 1"},
            ]

            # Should return unchanged when disabled (line 130)
            result = await history_mgr.manage_history(conversation_history)
            assert result == conversation_history

        asyncio.run(run_test())

    def test_manage_history_empty(self):
        """Test that manage_history handles empty history"""

        async def run_test():
            s = get_settings()
            history_mgr = ConversationHistoryManager(
                llm_model=s.DEFAULT_LLM_MODEL,
                enable_conversation_history=True,
                model_context_windows=s.MODEL_CONTEXT_WINDOWS,
                default_context_window=s.default_context_window,
            )

            # Empty history (line 130)
            result = await history_mgr.manage_history([])
            assert result == []

        asyncio.run(run_test())

    def test_manage_history_below_threshold(self):
        """Test that manage_history returns unchanged history when below threshold"""

        async def run_test():
            s = get_settings()
            history_mgr = ConversationHistoryManager(
                llm_model=s.DEFAULT_LLM_MODEL,
                enable_conversation_history=True,
                model_context_windows=s.MODEL_CONTEXT_WINDOWS,
                default_context_window=s.default_context_window,
            )

            # Small history that won't trigger summarization
            conversation_history = [
                {"role": "user", "content": "Short question"},
                {"role": "assistant", "content": "Short answer"},
            ]

            # Should return unchanged when below threshold
            result = await history_mgr.manage_history(conversation_history)
            assert result == conversation_history

        asyncio.run(run_test())

    def test_manage_history_above_threshold(self):
        """Test that manage_history compresses history when above threshold (lines 145-169)"""

        async def run_test():
            s = get_settings()

            # Create history manager with VERY aggressive settings to ensure compression triggers
            # Use a tiny context window and even smaller threshold
            history_mgr = ConversationHistoryManager(
                llm_model=s.DEFAULT_LLM_MODEL,
                enable_conversation_history=True,
                max_history_token_ratio=0.01,  # Only 1% of context window for history
                history_summarization_threshold=0.1,  # Trigger at 10% of that (very low!)
                model_context_windows={},  # Empty dict to force use of default
                default_context_window=500,  # Small window
            )

            # With context window of 500 tokens:
            # - max_history_tokens = 500 * 0.01 = 5 tokens
            # - summarize_threshold = 5 * 0.1 = 0.5 tokens (rounds to 0)
            # Actually, let's recalculate with better numbers:
            # - max_history_token_ratio=0.05 => 500 * 0.05 = 25 tokens max
            # - history_summarization_threshold=0.2 => 25 * 0.2 = 5 tokens threshold
            history_mgr.max_history_token_ratio = 0.05
            history_mgr.history_summarization_threshold = 0.2

            # Create messages with enough content to exceed 5 tokens
            # Each word is roughly 1-1.5 tokens, so we need several words per message
            # Each message has ~50+ tokens worth of content
            conversation_history = [
                {
                    "role": "user" if i % 2 == 0 else "assistant",
                    "content": " ".join([f"word{j}" for j in range(50)]),  # 50 words
                }
                for i in range(10)
            ]

            # Should trigger compression (lines 145-169)
            result = await history_mgr.manage_history(conversation_history)

            # Verify compression happened
            assert len(result) < len(conversation_history), (
                f"History should have been compressed. "
                f"Original: {len(conversation_history)} messages, "
                f"Result: {len(result)} messages"
            )

            # Verify structure: should have a system message (summary) + newer messages
            assert result[0]["role"] == "system", "First message should be system (summary)"
            assert "Previous conversation summary:" in result[0]["content"]

            # Verify newer messages are preserved
            # Should keep the second half of the conversation
            split_point = len(conversation_history) // 2
            newer_messages = conversation_history[split_point:]

            # Result should be: 1 summary + newer half
            assert len(result) == len(newer_messages) + 1, (
                f"Expected {len(newer_messages) + 1} messages "
                f"(1 summary + {len(newer_messages)} newer), got {len(result)}"
            )

            # Verify the newer messages are present (excluding the summary)
            for i, msg in enumerate(result[1:]):  # Skip first message (summary)
                expected_msg = newer_messages[i]
                assert msg["role"] == expected_msg["role"], f"Message {i}: role mismatch"
                assert msg["content"] == expected_msg["content"], f"Message {i}: content mismatch"

        asyncio.run(run_test())


class TestConversationSummary:
    """Test conversation summary functionality via API (background task)"""

    @pytest.mark.usefixtures("mock_crawler_service")
    def test_summary_creation_via_api(self, client, sample_agent_data, db_session):
        """
        Test that summary is created when message count reaches threshold via API.
        This tests the background task in routes.py that creates summary checkpoints.

        1. Make one API call to create the conversation
        2. Directly insert messages into the DB to reach threshold (fast)
        3. Make one more API call to trigger the summary background task
        """
        summary_threshold = 50

        # Create agent via API
        create_response = client.post("/api/v1/agents", json=sample_agent_data)
        assert create_response.status_code == 200
        agent_id = create_response.json()["id"]

        # Start a conversation with one API call
        first_response = client.post(
            f"/api/v1/agents/{agent_id}/chat",
            json={"message": "Initial question to start conversation"},
        )
        assert first_response.status_code == 200
        conversation_id = first_response.json()["data"]["conversation_id"]

        # OPTIMIZATION: Directly insert remaining messages to reach SUMMARY_THRESHOLD
        # This is 100x faster than making 24 API calls
        # We already have 2 messages from the first API call, need 48 more
        for i in range(2, summary_threshold):
            role = "user" if i % 2 == 0 else "assistant"
            message = MessageDB(
                id=str(uuid.uuid4()),
                conversation_id=conversation_id,
                role=role,
                content=f"Message {i} content",
                meta_data={},
                created_at=datetime.now(UTC),
            )
            db_session.add(message)
        db_session.commit()

        # Verify we have exactly SUMMARY_THRESHOLD messages
        message_count = db_session.query(MessageDB).filter(MessageDB.conversation_id == conversation_id).count()
        assert message_count == summary_threshold

        # Send one more message via API to trigger the background summary creation
        trigger_response = client.post(
            f"/api/v1/agents/{agent_id}/chat",
            json={
                "message": "This should trigger summary creation",
                "conversation_id": conversation_id,
            },
        )
        assert trigger_response.status_code == 200

        # Give background task time to complete (it's async)
        time.sleep(0.5)

        # Verify summary checkpoint was created by the background task
        summary = (
            db_session.query(ConversationSummaryDB)
            .filter(ConversationSummaryDB.conversation_id == conversation_id)
            .first()
        )

        # Summary should exist
        assert summary is not None, "Summary checkpoint should have been created"
        assert summary.summary_content is not None
        assert len(summary.summary_content) > 0
        assert summary.conversation_id == conversation_id
        # The summary should cover messages up to the trigger point
        # After the trigger API call, we have SUMMARY_THRESHOLD + 2 messages (user + assistant)
        # The summary is created for all messages at the time of creation
        assert int(summary.message_count) == summary_threshold + 2
