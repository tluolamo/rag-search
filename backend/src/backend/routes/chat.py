"""
Chat Routes

Handles chat interactions and conversation management.
Includes conversation history management with checkpoint summaries.
"""

import time
import uuid

from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException
from sqlalchemy.orm import Session

from backend.config import get_settings
from backend.models import (
    AgentDB,
    ConversationDB,
    ConversationSummaryDB,
    MessageDB,
    get_db,
    get_session,
)
from backend.observability import record_rag_metrics
from backend.query_engine import QueryEngine
from backend.query_engine.history_manager import ConversationHistoryManager
from backend.schemas import ChatRequest, ChatResponse
from backend.vector_store import collection_name_for_agent, count_collection
from rag_utils import get_logger

logger = get_logger(__name__)


async def create_conversation_summary_if_needed(
    conversation_id: str,
):
    """
    Check if conversation needs summarization and create checkpoint in background.

    Triggers summary creation when:
    - Message count since last summary > threshold (e.g., 50 messages)
    - OR total message count > threshold (if no summary exists)

    This runs asynchronously after the response is returned to the user.
    """
    with get_session() as db:
        # Get latest summary
        latest_summary = (
            db.query(ConversationSummaryDB)
            .filter(ConversationSummaryDB.conversation_id == conversation_id)
            .order_by(ConversationSummaryDB.created_at.desc())
            .first()
        )

        # Count messages since last summary (or all messages if no summary)
        if latest_summary:
            message_count = (
                db.query(MessageDB)
                .filter(
                    MessageDB.conversation_id == conversation_id,
                    MessageDB.created_at > latest_summary.summary_until_timestamp,
                )
                .count()
            )
        else:
            message_count = db.query(MessageDB).filter(MessageDB.conversation_id == conversation_id).count()

        # Threshold: summarize every 50 messages
        summary_threshold = 50

        if message_count >= summary_threshold:
            logger.info(
                f"[SUMMARY] Triggering summarization for conversation {conversation_id} ({message_count} messages)"
            )

            # Fetch messages to summarize
            if latest_summary:
                messages_to_summarize = (
                    db.query(MessageDB)
                    .filter(
                        MessageDB.conversation_id == conversation_id,
                        MessageDB.created_at > latest_summary.summary_until_timestamp,
                    )
                    .order_by(MessageDB.created_at)
                    .all()
                )
            else:
                messages_to_summarize = (
                    db.query(MessageDB)
                    .filter(MessageDB.conversation_id == conversation_id)
                    .order_by(MessageDB.created_at)
                    .all()
                )

            # Use history manager for summarization
            s = get_settings()
            history_mgr = ConversationHistoryManager(
                llm_model=s.DEFAULT_LLM_MODEL,
                enable_conversation_history=True,
                model_context_windows=s.MODEL_CONTEXT_WINDOWS,
                default_context_window=s.default_context_window,
            )

            history_to_summarize = [{"role": msg.role, "content": msg.content} for msg in messages_to_summarize]

            # Generate summary using LLM
            summary = await history_mgr._summarize_history(history_to_summarize)

            # Get timestamp of the last message in the summary
            last_message_time = messages_to_summarize[-1].created_at

            # Create summary checkpoint
            summary_record = ConversationSummaryDB(
                id=str(uuid.uuid4()),
                conversation_id=conversation_id,
                summary_content=summary,
                summary_until_timestamp=last_message_time,
                message_count=str(len(messages_to_summarize)),
            )
            db.add(summary_record)
            db.commit()

            logger.info(f"[SUMMARY] Created checkpoint covering {len(messages_to_summarize)} messages")


def get_conversation_history_with_checkpoint(db: Session, conversation_id: str) -> list[dict[str, str]]:
    """
    Efficiently fetch conversation history using checkpoint summaries.

    Strategy:
    1. Get latest summary checkpoint (if exists)
    2. Fetch only messages created AFTER checkpoint timestamp
    3. Return: [summary_message] + recent_messages

    This avoids fetching thousands of old messages for long conversations.
    """
    # Get latest summary for this conversation
    latest_summary = (
        db.query(ConversationSummaryDB)
        .filter(ConversationSummaryDB.conversation_id == conversation_id)
        .order_by(ConversationSummaryDB.created_at.desc())
        .first()
    )

    history = []

    if latest_summary:
        # Add summary as a system message at the start
        history.append(
            {
                "role": "system",
                "content": f"Previous conversation summary: {latest_summary.summary_content}",
            }
        )

        # Fetch only messages created AFTER the summary checkpoint
        messages = (
            db.query(MessageDB)
            .filter(
                MessageDB.conversation_id == conversation_id,
                MessageDB.created_at > latest_summary.summary_until_timestamp,
            )
            .order_by(MessageDB.created_at)
            .all()
        )
    else:
        # No summary exists - fetch all messages (first conversation or not yet summarized)
        messages = (
            db.query(MessageDB)
            .filter(MessageDB.conversation_id == conversation_id)
            .order_by(MessageDB.created_at)
            .all()
        )

    # Append recent messages
    history.extend({"role": str(msg.role), "content": str(msg.content)} for msg in messages)

    return history


def _check_collection_has_documents(agent_id: str) -> None:
    """Check if collection has documents. Raises HTTPException if not."""
    coll_name = collection_name_for_agent(agent_id)
    if count_collection(coll_name) == 0:
        raise HTTPException(
            status_code=404,
            detail=("Agent has no documents ingested yet. Please ingest documents and try again."),
        )


def validate_agent_has_documents(agent_id: str, db: Session) -> None:
    """
    Validate that agent exists and has documents ingested.

    Raises HTTPException if agent not found or has no documents.
    """
    # Check agent exists
    agent = db.query(AgentDB).filter(AgentDB.id == agent_id).first()
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")

    # Check documents ingested
    try:
        _check_collection_has_documents(agent_id)
    except HTTPException:
        raise
    except Exception:
        raise HTTPException(
            status_code=404,
            detail=("Agent's vector collection not found. Ingestion may still be running or hasn't been started."),
        ) from None


def record_success_metrics(agent_id: str, agent_name: str | None, result: dict, start_time: float) -> None:
    """Record observability metrics for successful chat request."""
    try:
        s = get_settings()
        measured_ms = (time.perf_counter() - start_time) * 1000.0
        record_rag_metrics(
            agent_id=agent_id,
            agent_name=agent_name,
            model=result.get("model", s.DEFAULT_LLM_MODEL),
            provider=s.LLM_PROVIDER,
            processing_time_ms=float(result.get("processing_time_ms", measured_ms) or measured_ms),
            refusal=bool(result.get("refusal", False) or False),
            tokens_used=int(result.get("tokens_used", 0) or 0),
            top1_score=None,
            status="success",
        )
    except Exception:
        pass


def record_error_metrics(agent_id: str, agent_name: str | None, start_time: float | None) -> None:
    """Record observability metrics for failed chat request."""
    try:
        processing_time_ms = 0.0
        if start_time is not None:
            try:
                processing_time_ms = (time.perf_counter() - start_time) * 1000.0
            except Exception:
                processing_time_ms = 0.0

        s = get_settings()
        record_rag_metrics(
            agent_id=agent_id,
            agent_name=agent_name,
            model=s.DEFAULT_LLM_MODEL,
            provider=s.LLM_PROVIDER,
            processing_time_ms=float(processing_time_ms or 0.0),
            refusal=False,
            tokens_used=0,
            top1_score=None,
            category="exception",
            status="error",
        )
    except Exception:
        pass


def _setup_conversation(
    agent_id: str,
    conversation_id: str | None,
    db: Session,
) -> str:
    """Create or get conversation, return conversation_id."""
    if not conversation_id:
        conversation_id = str(uuid.uuid4())
        conversation = ConversationDB(id=conversation_id, agent_id=agent_id)
        db.add(conversation)
        db.commit()
    return conversation_id


def _store_user_message(
    conversation_id: str,
    message: str,
    db: Session,
) -> None:
    """Store user message in database."""
    user_message = MessageDB(
        id=str(uuid.uuid4()),
        conversation_id=conversation_id,
        role="user",
        content=message,
        meta_data={},
    )
    db.add(user_message)
    db.commit()


async def _generate_response(
    agent_id: str,
    message: str,
    history: list,
    db: Session,
) -> dict:
    """Generate response using query engine."""
    db_agent = db.query(AgentDB).filter(AgentDB.id == agent_id).first()
    agent_config = db_agent.config if db_agent else None
    if not isinstance(agent_config, (dict, type(None))):
        agent_config = None
    query_engine = QueryEngine(agent_id, config=agent_config)
    return await query_engine.chat(message, conversation_history=history)


def _store_assistant_message(
    conversation_id: str,
    result: dict,
    db: Session,
) -> None:
    """Store assistant message in database."""
    assistant_message = MessageDB(
        id=str(uuid.uuid4()),
        conversation_id=conversation_id,
        role="assistant",
        content=result["answer"],
        meta_data={
            "confidence": result.get("confidence", 0.0),
            "tokens_used": result.get("tokens_used", 0),
        },
    )
    db.add(assistant_message)
    db.commit()


def setup_chat_routes(app: FastAPI) -> None:
    """Register chat routes"""

    @app.post("/api/v1/agents/{agent_id}/chat", response_model=ChatResponse, tags=["Chat"])
    async def chat(
        agent_id: str,
        request: ChatRequest,
        background_tasks: BackgroundTasks,
        db: Session = Depends(get_db),
    ):
        """
        Chat - Send a message to an agent

        Sends a message to an agent and receives an AI-generated response based on the
        agent's ingested documentation. Maintains conversation context automatically.

        **Path Parameters:**
        - `agent_id` (required): Unique agent identifier (UUID)

        **Request Body:**
        - `message` (required): User's question or message (1-2000 characters)
        - `conversation_id` (optional): Continue existing conversation (UUID)
        - `stream` (optional): Enable streaming response (default: false, not yet implemented)

        **Returns:**
        - `success`: Boolean indicating success
        - `data`: Response data object containing:
          - `answer`: AI-generated answer as plain text
          - `conversation_id`: Conversation ID for follow-up messages
          - `confidence`: Confidence score (0.0-1.0) based on retrieval relevance
        - `metadata`: Additional information:
          - `processing_time_ms`: Total processing time in milliseconds
          - `tokens_used`: Number of tokens consumed by the LLM
          - `model`: LLM model used for generation

        **Security:**
        - No runtime configuration overrides accepted
        - Message length limited to 2000 characters
        - Prompt injection protections in place

        **Example Request (new conversation):**
        ```json
        {
            "message": "How do I reset my password?",
            "stream": false
        }
        ```

        **Example Request (continuing conversation):**
        ```json
        {
            "message": "What if I don't receive the reset email?",
            "conversation_id": "660e8400-e29b-41d4-a716-446655440001"
        }
        ```

        **Example Response:**
        ```json
        {
            "success": true,
            "data": {
                "answer": "To reset your password, click on 'Forgot Password' on the login page...",
                "conversation_id": "660e8400-e29b-41d4-a716-446655440001",
                "confidence": 0.92
            },
            "metadata": {
                "processing_time_ms": 1250,
                "tokens_used": 156,
                "model": "qwen2.5:0.5b-instruct"
            }
        }
        ```

        **Errors:**
        - `404`: Agent not found or has no documents ingested
        - `422`: Invalid request (e.g., message too long)
        - `500`: Error generating response (e.g., Ollama not running)

        **Notes:**
        - First message in a conversation creates a new conversation_id
        - Include the returned conversation_id in subsequent messages for context
        - Confidence score reflects relevance of retrieved documentation
        - Response excludes source citations (LLM positioned as expert)
        """
        # Validate agent and documents
        validate_agent_has_documents(agent_id, db)
        agent = db.query(AgentDB).filter(AgentDB.id == agent_id).first()

        # Setup and store messages
        conversation_id = _setup_conversation(agent_id, request.conversation_id, db)
        history = get_conversation_history_with_checkpoint(db, conversation_id)
        _store_user_message(conversation_id, request.message, db)

        try:
            _t0 = time.perf_counter()
            result = await _generate_response(agent_id, request.message, history, db)
            _store_assistant_message(conversation_id, result, db)

            # Trigger background summarization check
            background_tasks.add_task(
                create_conversation_summary_if_needed,
                conversation_id,
            )

            # Record success metrics
            record_success_metrics(agent_id, getattr(agent, "name", None), result, _t0)

            s = get_settings()
            return ChatResponse(
                success=True,
                data={
                    "answer": result["answer"],
                    "conversation_id": conversation_id,
                    "confidence": result.get("confidence", 0.0),
                },
                metadata={
                    "processing_time_ms": result.get("processing_time_ms", 0),
                    "tokens_used": result.get("tokens_used", 0),
                    "model": result.get("model", s.DEFAULT_LLM_MODEL),
                },
            )
        except Exception:
            # Record error metrics
            try:
                _t0_val = _t0  # type: ignore[name-defined]
            except NameError:
                _t0_val = None
            record_error_metrics(agent_id, getattr(agent, "name", None), _t0_val)
            raise HTTPException(status_code=500, detail="An unexpected error occurred.") from None
