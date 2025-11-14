"""
Analytics Routes

Provides analytics and monitoring endpoints for agent usage statistics.
"""

from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy.orm import Session

from backend.models import AgentDB, ConversationDB, MessageDB, get_db
from backend.vector_store import (
    collection_name_for_agent,
    count_collection,
    get_unique_source_urls,
)


def _calculate_analytics_metrics(db: Session, agent_id: str, agent: AgentDB) -> dict:
    """Calculate analytics metrics for an agent."""
    conv_count = db.query(ConversationDB).filter(ConversationDB.agent_id == agent_id).count()

    conversations = db.query(ConversationDB).filter(ConversationDB.agent_id == agent_id).all()
    conv_ids = [c.id for c in conversations]

    msg_count = db.query(MessageDB).filter(MessageDB.conversation_id.in_(conv_ids)).count() if conv_ids else 0

    messages = (
        db.query(MessageDB).filter(MessageDB.conversation_id.in_(conv_ids), MessageDB.role == "assistant").all()
        if conv_ids
        else []
    )

    confidences = [
        msg.meta_data.get("confidence", 0) for msg in messages if msg.meta_data and "confidence" in msg.meta_data
    ]
    avg_confidence = sum(confidences) / len(confidences) if confidences else 0

    # Check chunk count and unique document count in vector DB
    collection_name = collection_name_for_agent(agent_id)
    try:
        chunk_count = count_collection(collection_name)
        doc_count = get_unique_source_urls(collection_name)
    except Exception:
        chunk_count = 0
        doc_count = 0

    return {
        "agent_id": agent_id,
        "conversation_count": conv_count,
        "message_count": msg_count,
        "average_confidence": round(avg_confidence, 2),
        "document_count": doc_count,
        "chunk_count": chunk_count,
        "created_at": agent.created_at.isoformat(),
    }


def _get_agent_analytics(agent_id: str, db: Session) -> dict:
    """Get analytics for an agent. Raises HTTPException if agent not found."""
    agent = db.query(AgentDB).filter(AgentDB.id == agent_id).first()
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")

    metrics = _calculate_analytics_metrics(db, agent_id, agent)
    return {"success": True, "data": metrics}


def _get_agent_document_count(agent_id: str) -> dict:
    """Get document count for an agent's collection."""
    try:
        count = count_collection(collection_name_for_agent(agent_id))
    except Exception:
        # Sanitize error details; global handlers will also catch raised exceptions
        return {
            "success": False,
            "message": "Collection not found or empty",
        }
    else:
        return {
            "success": True,
            "document_count": count,
            "collection_name": f"agent_{agent_id}",
        }


def setup_analytics_routes(app: FastAPI) -> None:
    """Register analytics routes"""

    @app.get("/api/v1/agents/{agent_id}/analytics", tags=["Analytics"])
    async def get_analytics(agent_id: str, db: Session = Depends(get_db)):
        """
        Get Analytics - Retrieve agent usage statistics

        Returns comprehensive analytics about agent usage including conversations,
        messages, confidence scores, and document counts.

        **Path Parameters:**
        - `agent_id` (required): Unique agent identifier (UUID)

        **Returns:**
        - `success`: Boolean indicating success
        - `data`: Analytics object containing:
          - `agent_id`: Agent identifier
          - `conversation_count`: Total number of conversations
          - `message_count`: Total number of messages (user + assistant)
          - `average_confidence`: Average confidence across all responses (0.0-1.0)
          - `document_count`: Number of unique source documents (URLs) indexed
          - `chunk_count`: Number of document chunks in vector database
          - `created_at`: Agent creation timestamp (ISO 8601)

        **Example Response:**
        ```json
        {
            "success": true,
            "data": {
                "agent_id": "550e8400-e29b-41d4-a716-446655440000",
                "conversation_count": 45,
                "message_count": 312,
                "average_confidence": 0.87,
                "document_count": 42,
                "chunk_count": 1523,
                "created_at": "2025-10-22T10:30:00Z"
            }
        }
        ```

        **Errors:**
        - `404`: Agent not found

        **Use Cases:**
        - Monitor agent usage and popularity
        - Evaluate response quality via confidence scores
        - Verify document ingestion completed (chunk_count > 0)
        - Track engagement metrics
        """
        return _get_agent_analytics(agent_id, db)

    @app.get("/api/v1/agents/{agent_id}/documents/count", tags=["Analytics"])
    async def get_document_count(agent_id: str):
        """
        Get Document Count - Check ingestion status

        Returns the number of document chunks in the agent's vector database.
        Useful for verifying that document ingestion has completed successfully.

        **Path Parameters:**
        - `agent_id` (required): Unique agent identifier (UUID)

        **Returns:**
        - `success`: Boolean indicating if collection was found
        - `document_count`: Number of document chunks (if successful)
        - `collection_name`: ChromaDB collection name
        - `error`: Error message (if failed)
        - `message`: Human-readable error description (if failed)

        **Example Response (success):**
        ```json
        {
            "success": true,
            "document_count": 1523,
            "collection_name": "agent_550e8400-e29b-41d4-a716-446655440000"
        }
        ```

        **Example Response (not yet ingested):**
        ```json
        {
            "success": false,
            "error": "Collection not found",
            "message": "Collection not found or empty"
        }
        ```

        **Use Cases:**
        - Verify crawler completed ingestion after agent creation
        - Debug why an agent isn't returning good responses
        - Monitor ingestion progress for large documentation sites

        **Notes:**
        - A count of 0 or error means documents haven't been ingested yet
        - Wait a few seconds to minutes after agent creation for crawling to complete
        - Large sites may take longer to crawl and process
        """
        return _get_agent_document_count(agent_id)
