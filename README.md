# RAG Search

Retrieval-Augmented Generation search engine for documentation.

- Backend: FastAPI + ChromaDB + SentenceTransformers; generation via Ollama by default
- Frontend: Streamlit app consuming the FastAPI

## Quick Start

### TL;DR - Scripts

If you just want to get running fast, from the repo root:

```bash
# install uv
brew install uv
# or
curl -LsSf https://astral.sh/uv/install.sh | sh

# install ollama
# go to below link, download, install and run Mac executable
https://ollama.com/download/mac

# or on Linux
curl -fsSL https://ollama.com/install.sh | sh

# pull the default model
ollama pull qwen2.5:0.5b-instruct  # default LLM model

# set up local deps (uv if present, else venv + pip)
./scripts/install.sh

# Activate venv
source .venv/bin/activate

# DBs in containers; backend + crawler + frontend locally
./scripts/start.sh
# or everything in containers via docker compose
./scripts/docker_up_all.sh

```

The hybrid option (`./scripts/start.sh`) is ideal for development: fast local iteration with database services isolated in containers.

### Prerequisites

- Python 3.12+
- [uv](https://github.com/astral-sh/uv) for package management
- [Ollama](https://ollama.ai) for local LLM (or OpenAI API key)
- [Docker Desktop](https://www.docker.com/products/docker-desktop)

### Installation

```bash
# Install uv if you haven't
curl -LsSf https://astral.sh/uv/install.sh | sh

# Install all workspace packages in editable mode
uv pip install -e backend/ -e crawler_service/ -e frontend/ -e shared/

# Or use the workspace sync (installs all packages + dev dependencies)
uv sync
```

Alternatively, run the one-liner installer:

```bash
./scripts/install.sh
```

## Common Tasks

This project uses [Poe the Poet](https://poethepoet.natn.io/) for task running. All tasks are defined in `pyproject.toml`.

### Quick Reference

```bash
# View all available tasks
poe --help

# Development workflow
poe install           # Initial setup
poe dev              # Start development servers
poe test             # Run tests
poe format           # Format code
poe lint             # Check code style

# Testing
poe test             # All tests with coverage
poe test-fast        # Quick test run
poe test-backend     # Backend tests only
poe test-crawler     # Crawler tests only

# Code quality
poe check            # Run all checks (CI-ready)
poe pre-commit       # Quick pre-commit checks

# Docker
poe docker-up        # Start all services
poe docker-down      # Stop services
```

For full task list, see `[tool.poe.tasks]` in `pyproject.toml`.

**Note**: If `poe` command is not found, use `.venv/bin/poe` or activate the virtual environment first with `source .venv/bin/activate`.

### Setup Ollama (Local LLM)

```bash
# Install Ollama
curl https://ollama.ai/install.sh | sh

# Pull the default model
ollama pull qwen2.5:0.5b-instruct  # Default (fast, small)

# Or try other models
ollama pull llama3.1:8b
ollama pull mistral:7b
ollama pull gemma2:9b
```

### Running the Application

#### Option 0: Scripts (recommended)

```bash
./scripts/start.sh              # hybrid: local services + container DBs
# or
./scripts/docker_up_all.sh      # full containers (API + frontend + crawler + DBs)
```

The hybrid script starts Postgres + Chroma in containers and runs the API, crawler, and Streamlit locally for a snappy dev loop. The containers script starts the full stack via docker compose.

#### Option 1: Unified start.py

```bash
python start.py
```

This starts backend and frontend together (no crawler). Use `./scripts/start.sh` to include the crawler.

#### Option 2: Manual startup

Terminal 1 - Backend:
```bash
uvicorn backend.api_server:app --reload --host 0.0.0.0 --port 8000
```

Terminal 2 - Frontend:
```bash
streamlit run frontend/main.py
```

Terminal 3 - Crawler:
```bash
uvicorn crawler_service.app:app --host 0.0.0.0 --port 8090
```

#### Option 3: Docker (everything in containers)

Start the full stack:

```bash
bash scripts/docker_up_all.sh
```

This brings up API + Frontend + Crawler (+ optional Ollama) in containers.

Verify and access:

```bash
# Check containers
docker compose ps

# View logs
docker compose logs -f api

# Access services
# - API: http://localhost:8000
# - Frontend: http://localhost:8501
```

Stop containers:

```bash
docker compose down
```

### Testing

```bash
# Run all tests with coverage (config in pyproject.toml)
poe test        # or: pytest

# Quick test run (faster, no coverage)
poe test-fast   # or: pytest -q --no-cov

# Test specific services
poe test-backend   # Backend tests only
poe test-crawler   # Crawler tests only
```

### Configuration

Edit [backend/config.py](backend/config.py) to customize:
- LLM model and provider
- Chunk sizes
- Retrieval parameters
- Token limits

### Troubleshooting

**Ollama not responding:**
```bash
# Start Ollama service
ollama serve
```

**Module not found:**
```bash
# Reinstall with uv
uv pip install -e .
```

**Port already in use:**
- Change `API_PORT` in `backend/config.py`
- Or kill the process: `lsof -ti:8000 | xargs kill -9`

### Documentation

For comprehensive guides on architecture, deployment, API usage, and development workflows, see the documentation in the `docs/` directory:

| Document | Purpose |
|----------|---------|
| **[docs/README.md](docs/README.md)** | Documentation index and quick links |
| **[docs/ARCHITECTURE.md](docs/ARCHITECTURE.md)** | System design, data flow, and deployment topology |
| **[docs/DEVELOPMENT.md](docs/DEVELOPMENT.md)** | Development setup, testing, debugging, and workflows |
| **[docs/API.md](docs/API.md)** | Complete REST API reference with examples |
| **[docs/SERVICES.md](docs/SERVICES.md)** | Backend, crawler, and frontend service details |
| **[docs/DEPLOYMENT.md](docs/DEPLOYMENT.md)** | Production deployment (Docker, Kubernetes, monitoring) |
| **[docs/DEPENDENCIES.md](docs/DEPENDENCIES.md)** | Dependency management and security practices |

Start with [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) for local setup and [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for system understanding.

# Docker Setup

All services use **multi-stage builds** for minimal image sizes and fast rebuilds. Each service has its Dockerfile in its own directory:
- `backend/Dockerfile` - FastAPI API server
- `frontend/Dockerfile` - Streamlit UI
- `crawler_service/Dockerfile` - Web crawler service
- `mocksite/Dockerfile` - Test site (nginx:alpine)

### Quick Start

```bash
# Start all services (builds automatically)
./scripts/docker_up_all.sh

# Stop all services
./scripts/docker_down_all.sh
```

The startup script automatically:
- Starts Ollama on the host if not running
- Pulls and warms up the default LLM model
- Starts all Docker services with health checks

### Manual Docker Commands

```bash
# Build and start
docker compose up -d --build

# Stop
docker compose down

# Rebuild specific service
docker compose build api
docker compose up -d api

# View logs
docker compose logs -f api
```

Key files:
- backend/api_server.py (FastAPI app)
- backend/query_engine.py (RAG retrieval + generation)
- backend/semantic_chunker.py (markdown-aware chunking)
- frontend/main.py (Streamlit UI)
- backend/config.py (central configuration)

## Ollama Configuration

### Native Ollama (Recommended for macOS)

For best performance on macOS, run Ollama natively on the host (uses Metal/ANE acceleration):

```bash
# Install from https://ollama.com/download
ollama serve
```

Configure the API to connect to host Ollama (default in `docker-compose.yml`):
```bash
OLLAMA_BASE_URL=http://host.docker.internal:11434
DEFAULT_LLM_MODEL=qwen2.5:0.5b-instruct
```

The `docker_up_all.sh` script automatically:
- Starts Ollama if not running
- Pulls the default model
- Warms up the model for fast responses

### Containerized Ollama (Alternative)

To run Ollama in Docker instead:
1. Uncomment the `ollama` service in `docker-compose.yml`
2. Set `OLLAMA_BASE_URL=http://ollama:11434`
3. Optionally enable `depends_on: [ollama]` for the API service

**Note**: The application uses PostgreSQL (via Docker) for persistence. Tests automatically use in-memory SQLite (`sqlite:///:memory:`) and don't persist data.

## API Documentation

To avoid duplication and drift, the Swagger UI is the single source of truth for endpoints, schemas, and examples:

- Backend API (agents, chat, analytics): http://localhost:8000/docs
- Crawler API (ingest, status): http://localhost:8090/docs

Alternative views and specs:

- Backend ReDoc: http://localhost:8000/redoc
- Crawler ReDoc: http://localhost:8090/redoc
- Backend OpenAPI JSON: http://localhost:8000/openapi.json
- Crawler OpenAPI JSON: http://localhost:8090/openapi.json

The sections below focus on practical workflows rather than endpoint reference.

### API Design Principles

1. **Security First**
   - Only HTTP/HTTPS URLs accepted
   - No runtime configuration overrides
   - Input validation and size limits
   - Prompt injection protections

2. **Simplicity**
   - Minimal required fields
   - Sensible defaults
   - No sources/citations in responses (LLM as expert)

3. **Observability**
   - Confidence scores on all responses
   - Processing time metrics
   - Detailed analytics endpoints
   - Crawl status monitoring

4. **Production Ready**
   - Async operations
   - Proper error handling
   - Comprehensive documentation
   - OpenAPI/Swagger specs

### Example Workflow

```bash
# 1. Create an agent
AGENT_ID=$(curl -X POST http://localhost:8000/api/v1/agents \
  -H "Content-Type: application/json" \
  -d '{"name": "Docs Bot", "source_url": "https://docs.example.com"}' \
  | jq -r '.id')

# 2. Wait for ingestion (check document count)
curl http://localhost:8000/api/v1/agents/$AGENT_ID/documents/count

# 3. Start chatting
curl -X POST http://localhost:8000/api/v1/agents/$AGENT_ID/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "What features are available?"}' \
  | jq '.data.answer'

# 4. Get analytics
curl http://localhost:8000/api/v1/agents/$AGENT_ID/analytics | jq
```

# RAG Documentation Chat System

A production-ready RAG (Retrieval Augmented Generation) system that enables users to create intelligent chat agents for documentation by simply providing a URL or uploading CSV data.

## 🎯 Project Overview

This system demonstrates expertise in:
- **RAG Architecture**: Custom retrieval and generation pipeline
- **Backend Development**: FastAPI with async operations
- **AI Integration**: OpenAI embeddings and LLMs
- **System Design**: Scalable, monitored, production-ready
- **Testing**: Comprehensive unit, integration, and RAG-specific tests
- **DevOps**: Docker, CI/CD ready, monitoring

## ✨ Features

- 🤖 **Multi-Agent Support**: Create unlimited agents for different documentation sources
- 🔍 **Semantic Search**: Vector-based retrieval with relevance scoring
- 💬 **Conversational Interface**: Context-aware chat with conversation history
- 📊 **Analytics Dashboard**: Track usage, confidence, and performance metrics
- 🎯 **Source Citations**: Transparent responses with document references
- ⚡ **High Performance**: Async architecture, caching, optimized queries
- 📈 **Monitoring**: Built-in metrics, logging, and evaluation framework
- 🔐 **Production Ready**: Error handling, validation, security measures

## 🏗️ Architecture

```
┌─────────────────┐
│  Streamlit UI   │
│   (Frontend)    │
└────────┬────────┘
         │
         ▼
┌─────────────────┐     ┌──────────────────┐
│   FastAPI API   │────▶│   RAG Pipeline   │
│   (Backend)     │     │  - Retrieval     │
└────────┬────────┘     │  - Generation    │
         │              └────────┬─────────┘
         ▼                       │
┌─────────────────┐             ▼
│   PostgreSQL    │     ┌──────────────────┐
│   (Metadata)    │     │    ChromaDB      │
└─────────────────┘     │  (Vector Store)  │
                        └──────────────────┘
```
