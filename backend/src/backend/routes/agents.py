"""
Agent Routes

CRUD operations for managing agents.
Handles agent creation, listing, retrieval, and deletion.
"""

import uuid

import httpx
from fastapi import Depends, FastAPI, HTTPException
from sqlalchemy.orm import Session

from backend.config import get_settings
from backend.models import AgentDB, ConversationDB, MessageDB, get_db
from backend.schemas import AgentCreate, AgentResponse
from backend.vector_store import collection_name_for_agent
from backend.vector_store import delete_collection as vs_delete_collection
from rag_utils import get_logger

logger = get_logger(__name__)


def _create_agent_db_record(agent: AgentCreate) -> AgentDB:
    """Create an AgentDB record from AgentCreate request."""
    agent_id = str(uuid.uuid4())
    s = get_settings()
    agent_config = {
        "embedding_model": s.DEFAULT_EMBEDDING_MODEL,
    }

    return AgentDB(
        id=agent_id,
        name=agent.name,
        description=agent.description,
        source_url=agent.source_url,
        config=agent_config,
    )


def _get_agent_or_404(db: Session, agent_id: str) -> AgentDB:
    """Get agent by ID or raise 404."""
    agent = db.query(AgentDB).filter(AgentDB.id == agent_id).first()
    if not agent:
        raise HTTPException(status_code=404, detail="Agent not found")
    return agent


async def _trigger_crawler_ingestion(agent_id: str, source_url: str, agent_name: str) -> None:
    """Trigger crawler service to ingest documents for an agent."""
    s = get_settings()
    try:
        async with httpx.AsyncClient(timeout=s.CRAWLER_HTTP_TIMEOUT) as client:
            crawler_url = f"{s.CRAWLER_SERVICE_URL}/ingest"
            payload = {
                "agent_id": agent_id,
                "url": source_url,
                "agent_name": agent_name,
                "embedding_model": s.DEFAULT_EMBEDDING_MODEL,
            }
            response = await client.post(crawler_url, json=payload)
            response.raise_for_status()
            logger.info(f"[Agent {agent_id}] Crawler ingestion triggered: {response.json()}")
    except Exception as e:
        logger.warning(f"[Agent {agent_id}] Warning: Failed to trigger crawler: {e}")


def setup_agent_routes(app: FastAPI) -> None:
    """Register agent CRUD routes"""

    @app.post("/api/v1/agents", response_model=AgentResponse, tags=["Agents"])
    async def create_agent(agent: AgentCreate, db: Session = Depends(get_db)):
        """
        Create Agent - Create a new documentation chat agent

        Creates a new agent and automatically triggers crawling and ingestion of the source URL.
        The agent will be ready to chat once the crawler finishes processing documents.

        **Request Body:**
        - `name` (required): Display name for the agent (1-100 characters)
        - `description` (optional): Description of what the agent knows about
        - `source_url` (required): HTTP/HTTPS URL to crawl

        **Security:**
        - Only http:// and https:// URLs are accepted
        - Runtime configuration overrides are not accepted

        **Example Request:**
        ```json
        {
            "name": "Product Documentation Bot",
            "description": "Answers questions about our product features",
            "source_url": "https://docs.example.com"
        }
        ```

        **Example Response:**
        ```json
        {
            "id": "550e8400-e29b-41d4-a716-446655440000",
            "name": "Product Documentation Bot",
            "description": "Answers questions about our product features",
            "source_url": "https://docs.example.com",
            "config": {},
            "created_at": "2025-10-22T10:30:00Z",
            "updated_at": "2025-10-22T10:30:00Z"
        }
        ```

        **Notes:**
        - Agent creation is immediate; crawling happens asynchronously
        - Check `/agents/{agent_id}/documents/count` to verify ingestion completed

        """
        db_agent = _create_agent_db_record(agent)
        db.add(db_agent)
        db.commit()
        db.refresh(db_agent)

        # Trigger crawler ingestion asynchronously
        await _trigger_crawler_ingestion(str(db_agent.id), agent.source_url, agent.name)

        return AgentResponse(**db_agent.__dict__)

    @app.get("/api/v1/agents", tags=["Agents"])
    async def list_agents(db: Session = Depends(get_db)):
        """
        List Agents - Get all agents

        Returns a list of all agents ordered by creation date (newest first).

        **Returns:**
        Array of agent objects, each containing:
        - `id`: Unique agent identifier (UUID)
        - `name`: Agent display name
        - `description`: Agent description
        - `source_url`: Original source URL
        - `config`: Agent configuration (empty object)
        - `created_at`: Creation timestamp (ISO 8601)
        - `updated_at`: Last update timestamp (ISO 8601)

        **Example Response:**
        ```json
        [
            {
                "id": "550e8400-e29b-41d4-a716-446655440000",
                "name": "Product Docs",
                "description": "Product documentation",
                "source_url": "https://docs.example.com",
                "config": {},
                "created_at": "2025-10-22T10:30:00Z",
                "updated_at": "2025-10-22T10:30:00Z"
            }
        ]
        ```
        """
        agents = db.query(AgentDB).order_by(AgentDB.created_at.desc()).all()
        return [AgentResponse(**agent.__dict__) for agent in agents]

    @app.get("/api/v1/agents/{agent_id}", response_model=AgentResponse, tags=["Agents"])
    async def get_agent(agent_id: str, db: Session = Depends(get_db)):
        """
        Get Agent - Retrieve agent details

        Returns detailed information about a specific agent.

        **Path Parameters:**
        - `agent_id` (required): Unique agent identifier (UUID)

        **Returns:**
        Agent object with all details

        **Errors:**
        - `404`: Agent not found

        **Example Response:**
        ```json
        {
            "id": "550e8400-e29b-41d4-a716-446655440000",
            "name": "Product Docs",
            "description": "Product documentation",
            "source_url": "https://docs.example.com",
            "config": {},
            "created_at": "2025-10-22T10:30:00Z",
            "updated_at": "2025-10-22T10:30:00Z"
        }
        ```
        """
        agent = _get_agent_or_404(db, agent_id)
        return AgentResponse(**agent.__dict__)

    @app.delete("/api/v1/agents/{agent_id}", tags=["Agents"])
    async def delete_agent(agent_id: str, db: Session = Depends(get_db)):
        """
        Delete Agent - Remove agent and all data

        Permanently deletes an agent and all associated data including:
        - Agent metadata
        - All conversations
        - All messages
        - Vector database collection (document chunks)

        **Path Parameters:**
        - `agent_id` (required): Unique agent identifier (UUID)

        **Returns:**
        - `success`: Boolean indicating success
        - `message`: Confirmation message

        **Example Response:**
        ```json
        {
            "success": true,
            "message": "Agent deleted successfully"
        }
        ```

        **Errors:**
        - `404`: Agent not found

        **Warning:**
        This operation is irreversible. All conversation history and ingested
        documents will be permanently deleted.
        """
        agent = _get_agent_or_404(db, agent_id)
        logger.info(f"[DELETE] Deleting agent {agent_id} ({agent.name})")
        _delete_agent_data(db, agent_id, agent)
        return {"success": True, "message": "Agent deleted successfully"}


def _delete_agent_data(db: Session, agent_id: str, agent: AgentDB) -> None:
    """Delete all data associated with an agent."""
    conversations = db.query(ConversationDB).filter(ConversationDB.agent_id == agent_id).all()
    for conv in conversations:
        db.query(MessageDB).filter(MessageDB.conversation_id == conv.id).delete()
        db.delete(conv)

    db.delete(agent)
    db.commit()

    try:
        vs_delete_collection(collection_name_for_agent(agent_id))
        logger.info(f"[DELETE] ✓ Deleted vector collection for agent {agent_id}")
    except Exception as e:
        logger.warning(f"[DELETE] Could not delete vector collection: {e}")

    logger.info(f"[DELETE] ✓ Agent {agent_id} deleted successfully")
