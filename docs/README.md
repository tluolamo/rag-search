# RAG Search Documentation

Welcome to the RAG Search documentation! This directory contains comprehensive guides for developers, operators, and users.

## Quick Links

- **[Architecture](./ARCHITECTURE.md)** - System design, components, and data flow
- **[Development Guide](./DEVELOPMENT.md)** - Local setup, testing, and contributing
- **[Deployment Guide](./DEPLOYMENT.md)** - Production deployment and operations
- **[API Documentation](./API.md)** - REST API endpoints and usage
- **[Services](./SERVICES.md)** - Individual service documentation
- **[Dependencies](./DEPENDENCIES.md)** - Dependency management and package info

## What is RAG Search?

RAG Search is a production-ready **Retrieval-Augmented Generation (RAG)** documentation chat system that combines:
- Web crawling and semantic document chunking
- Vector embeddings with ChromaDB
- LLM-powered question answering
- Real-time conversation management

## Key Features

✅ **Multi-agent support** - Create independent agents for different document sources
✅ **Semantic search** - Intelligent document retrieval using embeddings
✅ **Streaming responses** - Real-time answer generation
✅ **Conversation history** - Persistent chat with context summarization
✅ **Type-safe** - Full Python type hints (mypy passing)
✅ **Well-tested** - 183 tests, 84%+ coverage
✅ **Observable** - OpenTelemetry metrics and tracing
✅ **Container-ready** - Docker Compose for easy deployment

## Project Structure

```
rag-search/
├── backend/              # FastAPI RAG engine
├── crawler_service/      # Document ingestion service
├── frontend/             # Streamlit UI
├── shared/               # Shared utilities
├── docs/                 # This directory
├── scripts/              # Development scripts
└── docker-compose.yml    # Multi-service orchestration
```

## Getting Started

### For Developers
1. Start with [Development Guide](./DEVELOPMENT.md)
2. Review [Architecture](./ARCHITECTURE.md) to understand the system
3. Check [API Documentation](./API.md) for REST endpoints

### For Operators
1. Read [Deployment Guide](./DEPLOYMENT.md)
2. Review [Services](./SERVICES.md) for operational details
3. Check [Dependencies](./DEPENDENCIES.md) for package information

### For Users
1. Explore the [API Documentation](./API.md)
2. Try the Streamlit frontend at `http://localhost:8501`

## Common Tasks

```bash
# Development
poe dev                 # Start all services locally
poe test                # Run test suite
poe lint                # Check code style
poe type-check          # Type checking with mypy

# Docker
poe docker-up           # Start services in Docker
poe docker-down         # Stop Docker services

# Utilities
poe clean               # Clean cache and build artifacts
poe format              # Auto-format code
poe check               # Run all checks
```

See [Development Guide](./DEVELOPMENT.md#common-tasks) for full task list.

## Technology Stack

| Component | Technology | Purpose |
|-----------|-----------|---------|
| API | FastAPI | REST endpoints |
| Web Framework | Streamlit | User interface |
| LLM | Ollama / LiteLLM | Language model inference |
| Vector DB | ChromaDB | Semantic embeddings |
| Database | PostgreSQL | Data persistence |
| Caching | Redis | Performance optimization |
| Embeddings | Sentence Transformers | Text vectorization |
| Observability | OpenTelemetry | Metrics & tracing |

## Environment

- **Python**: 3.12+
- **OS**: macOS, Linux, Windows (with WSL)
- **Docker**: Required for production

## Support & Contributions

For questions or contributions:
1. Check existing documentation
2. Review [Development Guide](./DEVELOPMENT.md#contributing)
3. Open an issue or pull request

---

**Last Updated**: December 7, 2025
**Status**: Production-ready (Phase 5 - Developer Experience)
