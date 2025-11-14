"""
Routes Package

Aggregates all route modules for the FastAPI application.
Organized by REST resource: system, agents, chat, analytics.
"""

from fastapi import FastAPI

from .agents import setup_agent_routes
from .analytics import setup_analytics_routes
from .chat import setup_chat_routes
from .system import setup_system_routes


def setup_routes(app: FastAPI) -> None:
    """
    Register all API routes on the FastAPI app.

    Routes are organized into logical modules:
    - System: Health checks and API information
    - Agents: CRUD operations for agents
    - Chat: Message handling and conversation management
    - Analytics: Usage statistics and monitoring
    """
    setup_system_routes(app)
    setup_agent_routes(app)
    setup_chat_routes(app)
    setup_analytics_routes(app)


__all__ = ["setup_routes"]
