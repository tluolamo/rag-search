# Services Documentation

Detailed information about each service in the RAG Search system.

## Backend Service

**Port**: 8000
**Language**: Python (FastAPI)
**Location**: `backend/src/backend/`

### Overview

The central API service that orchestrates the RAG pipeline. All requests flow through here.

### Key Responsibilities

- REST API endpoints for agents and conversations
- RAG query orchestration (retrieval + generation)
- Conversation history and message management
- Agent lifecycle (create, read, delete)
- Analytics and metrics collection
- Authentication and authorization
- Error handling and logging

### Environment Variables

```bash
# LLM Configuration
DEFAULT_LLM_MODEL=qwen2.5:0.5b
OLLAMA_BASE_URL=http://localhost:11434
LLM_PROVIDER=ollama

# Database
DATABASE_URL=postgresql+psycopg://rag:ragpassword@localhost:5432/rag

# Cache
REDIS_HOST=localhost
REDIS_PORT=6379
CACHE_TTL=3600

# API
API_HOST=0.0.0.0
API_PORT=8000

# Observability
OPENTELEMETRY_ENABLED=1
OTEL_EXPORTER_OTLP_ENDPOINT=http://localhost:4317
```

### Health Check

```bash
curl http://localhost:8000/health
```

Returns status of all dependencies:
- PostgreSQL database
- Redis cache
- ChromaDB vector store
- Ollama LLM service

### Key Endpoints

- `GET /health` - System health status
- `POST /api/v1/agents` - Create agent
- `GET /api/v1/agents` - List agents
- `GET /api/v1/agents/{id}` - Get agent
- `DELETE /api/v1/agents/{id}` - Delete agent
- `POST /api/v1/agents/{id}/chat` - Chat with agent
- `GET /api/v1/agents/{id}/conversations` - List conversations
- `GET /analytics/agents/{id}` - Get analytics

See [API Documentation](./API.md) for complete reference.

### Performance Tips

1. **Caching**: Semantic cache prevents repeated LLM calls
2. **Connection Pooling**: SQLAlchemy pools database connections
3. **Redis TTL**: Configure cache expiration in `config.py`
4. **Batch Operations**: Process multiple queries in parallel

### Troubleshooting

| Issue | Cause | Solution |
|-------|-------|----------|
| Connection refused | Service not running | `docker-compose up api` |
| 503 Service Unavailable | Ollama down | `ollama serve` |
| 504 Gateway Timeout | Slow LLM response | Increase timeout or check Ollama |
| Database errors | PostgreSQL issue | `docker-compose logs db` |

---

## Crawler Service

**Port**: 8090
**Language**: Python (FastAPI)
**Location**: `crawler_service/src/crawler_service/`

### Overview

Handles document ingestion, processing, and vector embedding generation. Runs independently but is triggered by the backend API.

### Key Responsibilities

- Web crawling with depth control
- HTML to Markdown conversion
- Semantic document chunking
- Embedding generation (using SentenceTransformers)
- ChromaDB collection management
- Crawl statistics and tracking
- URL validation and deduplication

### Environment Variables

```bash
# Server
HOST=0.0.0.0
PORT=8090

# Database
DATABASE_URL=postgresql+psycopg://rag:ragpassword@localhost:5432/rag

# Vector Database
CHROMA_SERVER_HOST=chroma
CHROMA_SERVER_HTTP_PORT=8000

# Crawling
MAX_URLS=1000           # Max URLs per crawl
CRAWL_DEPTH=3          # Max depth to follow
TIMEOUT_SECONDS=30     # Request timeout
USER_AGENT=RAGSearch/1.0

# Embeddings
EMBEDDING_MODEL=all-MiniLM-L6-v2
BATCH_SIZE=32          # Embedding batch size
```

### Key Endpoints

- `POST /crawl` - Start crawl for agent
- `GET /crawl/{crawl_id}` - Get crawl status
- `GET /health` - Health check

### Crawling Process

1. **URL Discovery** - Start with source URL, discover new URLs
2. **HTML Parsing** - Convert HTML to Markdown
3. **Chunking** - Split by semantic structure (headings)
4. **Embedding** - Generate vector embeddings
5. **Storage** - Store in ChromaDB with metadata

### Semantic Chunking

Documents are split at heading boundaries to maintain semantic coherence:

```markdown
# Main Heading
Content for main section...

## Sub Heading
Content for sub-section...
```

Becomes separate chunks with metadata linking them through heading hierarchy.

### Performance Tips

1. **Parallel Crawling**: Process URLs in parallel
2. **Batch Embeddings**: Generate embeddings in batches
3. **URL Deduplication**: Skip already-processed URLs
4. **Depth Limiting**: Reduce `CRAWL_DEPTH` for large sites

### Troubleshooting

| Issue | Cause | Solution |
|-------|-------|----------|
| Crawl hangs | Network timeout | Increase `TIMEOUT_SECONDS` |
| Out of memory | Too many URLs | Reduce `MAX_URLS` |
| Embedding failures | ChromaDB down | `docker-compose up chroma` |
| Chunking issues | Complex HTML | Review `chunker.py` logic |

---

## Frontend Service

**Port**: 8501
**Language**: Python (Streamlit)
**Location**: `frontend/src/frontend/`

### Overview

User-facing interface for interacting with RAG agents through a modern web chat interface.

### Key Features

- **Agent Selection**: Choose which agent to chat with
- **Conversation History**: View and resume conversations
- **Real-time Streaming**: Stream responses as generated
- **Confidence Scores**: Display relevance confidence
- **Processing Metrics**: Show tokens used and response time

### Environment Variables

```bash
# API Configuration
API_BASE_URL=http://api:8000/api/v1

# Streamlit
STREAMLIT_SERVER_PORT=8501
STREAMLIT_SERVER_ADDRESS=0.0.0.0
STREAMLIT_CLIENT_SHOW_ERROR_DETAILS=true

# Session
SESSION_TIMEOUT_SECONDS=3600
```

### Architecture

```
main.py
├── Sidebar
│   ├── Agent selector
│   ├── Conversation history
│   └── Settings
├── Chat Display
│   ├── Message history
│   └── Input box
└── Metrics Display
    ├── Processing time
    ├── Tokens used
    └── Confidence
```

### Development

To modify the UI:

1. Edit `src/frontend/main.py`
2. Streamlit auto-reloads on save
3. Changes appear at http://localhost:8501

### Performance Tips

1. **Session State**: Cache agent list to reduce API calls
2. **Lazy Loading**: Load conversation history on demand
3. **Message Pagination**: Load older messages incrementally

### Troubleshooting

| Issue | Cause | Solution |
|-------|-------|----------|
| Can't connect to API | Backend down | Check `docker-compose ps` |
| Slow page loads | Large history | Implement pagination |
| Streaming not working | Backend issue | Check API logs |

---

## Shared Utilities

**Location**: `shared/src/rag_utils/`

### Overview

Common code shared across all services.

### Current Modules

- `logging_config.py` - Unified logging setup with OpenTelemetry

### Future Modules

- `types.py` - Common type definitions
- `exceptions.py` - Exception hierarchy
- `database.py` - Database utilities
- `api_client.py` - HTTP client utilities

### Using Shared Code

```python
from rag_utils import get_logger

logger = get_logger(__name__)
logger.info("Service started")
```

---

## Service Communication

### Backend → Crawler

```
POST /crawl
{
  "agent_id": "...",
  "source_url": "https://example.com",
  "config": { "depth": 3, "max_urls": 1000 }
}
```

### Backend → ChromaDB

```
Query vectors by similarity
Retrieve top-k chunks with metadata
```

### Frontend → Backend

```
POST /api/v1/agents/{id}/chat
{
  "message": "...",
  "conversation_id": "..."
}
```

---

## Monitoring

### Health Checks

Each service exposes a health endpoint:

```bash
curl http://localhost:8000/health          # Backend
curl http://localhost:8090/health          # Crawler
```

### Logs

View service logs:

```bash
docker-compose logs api                    # Backend
docker-compose logs crawler                # Crawler
docker-compose logs frontend               # Frontend
```

### Metrics

When observability is enabled:

- Prometheus: http://localhost:9090
- Grafana: http://localhost:3000 (admin/admin)
- Tempo: http://localhost:3200

---

## Scaling Services

### Horizontal Scaling (Multiple Instances)

**Backend**:
- Run multiple API instances behind load balancer
- Share PostgreSQL and Redis
- Stateless design allows scaling

**Crawler**:
- Distribute URLs across multiple crawler instances
- Coordinate via database
- Scale to handle large crawls

**Frontend**:
- Run behind reverse proxy (nginx)
- Streamlit sessions are client-specific
- No state sharing needed

### Vertical Scaling (Increase Resources)

- Increase memory for embedding generation
- Add CPU cores for parallel crawling
- Increase PostgreSQL buffer pool
- Scale Redis memory for caching

---

**Last Updated**: December 7, 2025
