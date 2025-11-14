"""
System Routes

Health check and root endpoint for API status.
"""

import httpx
from fastapi import FastAPI

from backend.config import get_settings
from rag_utils import get_logger

logger = get_logger(__name__)


def setup_system_routes(app: FastAPI) -> None:
    """Register system routes (root, health check)"""

    @app.get("/", tags=["System"])
    async def root():
        """
        API Root - Get API information

        Returns basic information about the API including version, status, and configured models.

        **Returns:**
        - `message`: API description
        - `version`: API version
        - `status`: Operational status
        - `llm`: Default LLM model name
        - `embedding`: Embedding model name
        """
        return {
            "message": "RAG Documentation Chat API (Local LLM)",
            "version": "1.0.0",
            "status": "operational",
            "llm": "llama3.2:3b",
            "embedding": "all-MiniLM-L6-v2",
        }

    @app.get("/health", tags=["System"])
    async def health_check():
        """
        Health Check - Verify system dependencies

        Checks connectivity to Ollama LLM service and returns available models.

        **Returns:**
        - `status`: "healthy" if Ollama is reachable, "degraded" otherwise
        - `ollama`: Connection status ("connected" or "disconnected")
        - `models`: List of available Ollama models (if connected)
        - `message`: Error message if disconnected

        **Example Response (healthy):**
        ```json
        {
            "status": "healthy",
            "ollama": "connected",
            "models": [{"name": "llama3.2:3b"}, {"name": "qwen2.5:0.5b-instruct"}]
        }
        ```
        """
        try:
            s = get_settings()
            async with httpx.AsyncClient() as client:
                response = await client.get(f"{s.OLLAMA_BASE_URL}/api/tags")
                return {
                    "status": "healthy",
                    "ollama": "connected",
                    "models": response.json() if response.status_code == 200 else [],
                }
        except Exception as e:
            logger.warning(f"[HEALTH] Ollama connectivity check failed: {e}")
            return {
                "status": "degraded",
                "ollama": "disconnected",
                "message": "Ollama not running. Start with: ollama serve",
            }
