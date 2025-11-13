#!/usr/bin/env python3
"""
API Server Entry Point

Starts the FastAPI server for the RAG system.
Uses uvicorn for serving.

Usage:
    python -m backend.api_server

    Or with uvicorn directly:
    uvicorn backend.api_server:app --reload

Note: Requires the package to be installed in editable mode:
    uv pip install -e .
"""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from rag_utils import get_logger, setup_logging

from .config import get_settings
from .error_handlers import install_exception_handlers
from .models import init_db
from .observability import setup_observability
from .routes import setup_routes

# Load settings
settings = get_settings()

# Initialize logging
setup_logging(
    log_level=settings.LOG_LEVEL,
    json_logs=(settings.LOG_FORMAT == "json"),
    log_file=settings.LOG_FILE,
    max_bytes=settings.LOG_FILE_MAX_BYTES,
    backup_count=settings.LOG_FILE_BACKUP_COUNT,
)
logger = get_logger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Initialize database (creates tables if needed)
    init_db()

    # Log startup configuration
    logger.info("=" * 80)
    logger.info(f"{settings.API_TITLE} v{settings.API_VERSION}")
    logger.info("=" * 80)
    logger.info(f"API Server:      http://{settings.API_HOST}:{settings.API_PORT}")
    logger.info(f"LLM Provider:    {settings.LLM_PROVIDER}")
    logger.info(f"LLM Model:       {settings.DEFAULT_LLM_MODEL}")
    logger.info(f"Embedding Model: {settings.DEFAULT_EMBEDDING_MODEL}")
    logger.info("Vector DB:       ChromaDB (shared instance)")
    logger.info("")
    logger.info("NOTE: This server does NOT process documents.")
    logger.info("      For data ingestion, use the crawler service at http://localhost:8090")
    logger.info("=" * 80)
    logger.info("")

    yield


# Initialize FastAPI app
app = FastAPI(
    title=settings.API_TITLE,
    version=settings.API_VERSION,
    description="Multi-agent RAG system with local LLM support",
    lifespan=lifespan,
)

# Initialize observability (no-op if not enabled)
try:
    setup_observability(app)
except Exception as _obs_e:
    logger.info("Observability disabled or failed to init: %s", _obs_e)

# CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Setup all API routes
setup_routes(app)

# Install global exception handlers (sanitize error responses)
install_exception_handlers(app)

# Entry point for running with python directly
if __name__ == "__main__":
    import uvicorn

    logger.info("=" * 80)
    logger.info(f"{settings.API_TITLE} v{settings.API_VERSION}")
    logger.info("=" * 80)
    logger.info(f"API Server:      http://{settings.API_HOST}:{settings.API_PORT}")
    logger.info(f"LLM Provider:    {settings.LLM_PROVIDER}")
    logger.info(f"LLM Model:       {settings.DEFAULT_LLM_MODEL}")
    logger.info(f"Embedding Model: {settings.DEFAULT_EMBEDDING_MODEL}")
    logger.info("Vector DB:       ChromaDB (shared instance)")
    logger.info("")
    logger.info("NOTE: This server does NOT process documents.")
    logger.info("      For data ingestion, use the crawler service at http://localhost:8090")
    logger.info("=" * 80)
    logger.info("")

    uvicorn.run(
        "backend.api_server:app",
        host=settings.API_HOST,
        port=settings.API_PORT,
        reload=settings.API_RELOAD,
    )
