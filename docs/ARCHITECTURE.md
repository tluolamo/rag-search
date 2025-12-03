# Architecture

## System Overview

RAG Search is a distributed system for document-based question answering using Retrieval-Augmented Generation (RAG). It consists of three main services that work together to ingest, retrieve, and generate answers from documents.

```
┌─────────────┐         ┌──────────────────┐         ┌──────────────┐
│  Frontend   │         │   Backend API    │         │   Crawler    │
│ (Streamlit) │◄───────►│   (FastAPI)      │◄───────►│  (FastAPI)   │
└─────────────┘         └──────────────────┘         └──────────────┘
       │                        │                           │
       │                        ▼                           ▼
       │                   ┌──────────────┐          ┌──────────────┐
       └──────────────────►│ QueryEngine  │          │ Crawler      │
                           │ - Retrieval  │          │ - HTML Parse │
                           │ - Generation │          │ - Chunking   │
                           │ - Caching    │          │ - Embedding  │
                           └────┬─────────┘          └────┬─────────┘
                                │                         │
                    ┌───────────┴──────────┬──────────────┘
                    │                      │
                    ▼                      ▼
            ┌─────────────────┐   ┌──────────────────┐
            │    ChromaDB     │   │  PostgreSQL      │
            │  (Vector Store) │   │  (Data Store)    │
            └─────────────────┘   └──────────────────┘
                    │
                    ▼
            ┌─────────────────┐
            │  Redis Cache    │
            └─────────────────┘
```

## Components

### 1. Backend Service (FastAPI)

**Location**: `backend/src/backend/`

The central API service that orchestrates RAG queries and manages application state.

**Responsibilities**:
- REST API endpoints for agents, chat, and analytics
- Query engine orchestration (retrieval + generation)
- Conversation history management
- Agent lifecycle management
- Observability and metrics

**Key Modules**:
- `api_server.py` - FastAPI app setup and routing
- `query_engine/` - RAG query logic
  - `retriever.py` - Document retrieval from ChromaDB
  - `generator.py` - LLM response generation
  - `engine.py` - Query orchestration
- `routes/` - API endpoints
  - `agents.py` - Agent CRUD operations
  - `chat.py` - Conversation endpoints
  - `analytics.py` - Usage metrics
- `models.py` - SQLAlchemy ORM models
- `cache/` - Caching strategies (semantic, Redis)

**Dependencies**: FastAPI, SQLAlchemy, ChromaDB, LiteLLM, Redis, OpenTelemetry

### 2. Crawler Service (FastAPI)

**Location**: `crawler_service/src/crawler_service/`

Handles document ingestion, processing, and embedding generation.

**Responsibilities**:
- Web crawling and URL discovery
- HTML to Markdown conversion
- Semantic document chunking
- Embedding generation
- Vector storage in ChromaDB
- Crawl tracking and statistics

**Key Modules**:
- `crawler.py` - Web crawling with depth control
- `html_parser.py` - HTML to Markdown conversion
- `markdown_parser.py` - Markdown parsing and preprocessing
- `chunker.py` - Semantic chunking with heading hierarchy
- `db_manager.py` - ChromaDB and embedding management
- `url_utils.py` - URL validation and normalization

**Dependencies**: FastAPI, BeautifulSoup4, Markdownify, Sentence Transformers, ChromaDB

### 3. Frontend Service (Streamlit)

**Location**: `frontend/src/frontend/`

User-facing chat interface for interacting with RAG agents.

**Responsibilities**:
- Agent selection and conversation UI
- Message display and streaming responses
- Conversation history browsing
- Session management

**Key Features**:
- Real-time chat interface
- Agent switching
- Conversation persistence
- Confidence scores and metrics

### 4. Shared Utilities

**Location**: `shared/src/rag_utils/`

Common code shared across services.

**Modules**:
- `logging_config.py` - Unified logging setup

**Future Expansion**:
- Common type definitions
- Exception hierarchy
- Database utilities
- API clients

## Data Flow

### Document Ingestion Flow

```
1. User creates agent with source URL
   └─► POST /api/v1/agents

2. Backend creates agent record and ChromaDB collection
   └─► Database: Agent record
   └─► ChromaDB: Empty collection

3. Backend triggers crawler service
   └─► POST /crawler/ingest

4. Crawler fetches and processes documents
   ├─► HTTP GET source URL
   ├─► Parse HTML → Markdown
   ├─► Split into chunks (semantic)
   ├─► Generate embeddings
   └─► Store in ChromaDB with metadata

5. Crawler returns statistics
   └─► Stored in database for analytics
```

### Query Flow

```
1. User sends message
   └─► POST /api/v1/agents/{agent_id}/chat

2. Backend stores user message
   └─► Database: MessageDB record

3. Backend retrieves conversation history
   └─► Database: Previous MessageDB records
   └─► Optional: Load conversation summary for context

4. Query engine executes RAG pipeline
   ├─► Input Validator
   │   ├─► Prompt injection check (LLM Guard)
   │   ├─► Input normalization (optional)
   │   └─► Cache hit check (semantic cache)
   │
   ├─► If cache miss:
   │   ├─► Retriever
   │   │   ├─► Multi-query expansion (generate rewrites)
   │   │   ├─► Vector search in ChromaDB (top-k retrieval)
   │   │   ├─► Neighbor augmentation (add related chunks)
   │   │   └─► Merge and rank results
   │   │
   │   └─► Generator
   │       ├─► Build prompt with retrieved context
   │       ├─► Call LLM (local Ollama or external)
   │       └─► Stream response to client
   │
   └─► Cache response for future queries

5. Backend stores assistant message
   └─► Database: MessageDB record

6. Background tasks
   ├─► Check conversation length for summarization
   ├─► Record metrics and analytics
   └─► Update embeddings if needed

7. Response returned to frontend
   └─► ChatResponse with answer, confidence, metadata
```

## Deployment Topology

### Local Development

```
┌─────────────────────────────────────────────┐
│  Developer Machine (.venv)                  │
│  ┌──────────────┐  ┌──────────────┐         │
│  │ Backend Dev  │  │ Frontend Dev │         │
│  │ localhost:80 │  │ localhost:85 │         │
│  └──────────────┘  └──────────────┘         │
│         │               │                   │
│         ▼               ▼                   │
│  ┌─────────────────────────┐                │
│  │  Crawler Service (Dev)  │                │
│  │  localhost:8090         │                │
│  └──────────────┬──────────┘                │
│                 │                           │
│  ┌──────────────┴──────────────────────┐    │
│  │  External Services (Docker)         │    │
│  │  - PostgreSQL (localhost:5432)      │    │
│  │  - ChromaDB (localhost:8001)        │    │
│  │  - Redis (localhost:6379)           │    │
│  │  - Ollama (localhost:11434)         │    │
│  └─────────────────────────────────────┘    │
└─────────────────────────────────────────────┘
```

### Docker Compose (Full Stack)

```
┌────────────────────────────────────────────┐
│  Docker Network                            │
│                                            │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐  │
│  │ Frontend │  │ Backend  │  │ Crawler  │  │
│  │:8501     │  │:8000     │  │:8090     │  │
│  └────┬─────┘  └────┬─────┘  └────┬─────┘  │
│       │             │             │        │
│  ┌────┴─────────────┴─────────────┴────┐   │
│  │  Internal Docker Network            │   │
│  │  - PostgreSQL:5432                  │   │
│  │  - ChromaDB:8000                    │   │
│  │  - Redis:6379                       │   │
│  │  - OTel Collector:4317              │   │
│  │  - Prometheus:9090                  │   │
│  │  - Grafana:3000                     │   │
│  │  - Tempo:3200                       │   │
│  └─────────────────────────────────────┘   │
│                                            │
└────────────────────────────────────────────┘
       ▲
       │ Exposed Ports
       │
   ┌───┴──────────────────────┐
   │  Host Machine            │
   │  :8501  (Frontend)       │
   │  :8000  (API)            │
   │  :8090  (Crawler)        │
   │  :3000  (Grafana)        │
   │  :9090  (Prometheus)     │
   └──────────────────────────┘
```

## Storage Architecture

### PostgreSQL (Application Data)

**Schema**:
```sql
-- Agents
agents {
  id (UUID, PK)
  name
  source_url
  config (JSONB)
  created_at
}

-- Conversations
conversations {
  id (UUID, PK)
  agent_id (FK)
  created_at
}

-- Messages
messages {
  id (UUID, PK)
  conversation_id (FK)
  role (user|assistant)
  content (TEXT)
  metadata (JSONB)
  created_at
}

-- Conversation Summaries (checkpoints)
conversation_summaries {
  id (UUID, PK)
  conversation_id (FK)
  summary_text
  messages_count
  created_at
}
```

### ChromaDB (Vector Storage)

**Collections**: `agent_{agent_id}`

**Chunk Structure**:
```json
{
  "id": "chunk_uuid",
  "content": "markdown chunk text",
  "metadata": {
    "source_url": "...",
    "heading": "...",
    "heading_level": 1,
    "heading_path": "...",
    "parent_h1": "...",
    "parent_h2": "...",
    "chunk_index": 0
  },
  "embedding": [768-dim vector]
}
```

### Redis (Cache)

**Key Patterns**:
- `semantic_cache:hash(query)` - Query response cache
- `metrics:agent_{id}` - Usage statistics
- `session:{session_id}` - Session data

## Scalability Considerations

### Horizontal Scaling

**Backend API**:
- Stateless design allows multiple instances
- Load balance via reverse proxy (nginx, HAProxy)
- Shared PostgreSQL and Redis

**Crawler Service**:
- Process URLs in parallel
- Queue-based job distribution
- Independent ChromaDB writes per agent collection

**Vector Database**:
- ChromaDB supports clustering
- Can scale to millions of embeddings
- Distributed storage for multi-agent scenarios

### Vertical Scaling

- Increase embedding model concurrency
- Tune PostgreSQL for higher throughput
- Increase Redis memory and eviction policies
- Parallel LLM inference (batching)

### Performance Optimization

- Semantic caching reduces LLM calls
- Embedding caching in Redis
- Query rewrites and multi-query retrieval
- Neighbor augmentation for better context
- Conversation summarization for long histories

## Security

### Authentication
- Bearer token support (JWT-ready)
- API key validation per agent

### Data Protection
- Encrypted PostgreSQL connections
- TLS/SSL for ChromaDB communication
- Prompt injection detection (LLM Guard)
- Input validation and sanitization

### Observability
- OpenTelemetry tracing
- Prometheus metrics
- Grafana dashboards
- Tempo distributed tracing

---

**Architecture Version**: 1.0
**Last Updated**: December 7, 2025
