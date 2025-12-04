# Development Guide

This guide covers local development setup, testing, debugging, and contributing to RAG Search.

## Quick Start

### Prerequisites

- **Python**: 3.12+ (install from [python.org](https://www.python.org/))
- **Git**: For version control
- **Docker**: Optional, for running services (PostgreSQL, ChromaDB, Redis, Ollama)
- **Ollama**: Optional, for local LLM inference ([ollama.com](https://ollama.com))

### Setup (5 minutes)

```bash
# 1. Clone repository
git clone https://github.com/tuukka/rag-search.git
cd rag-search

# 2. Install (creates .venv and installs all services)
./scripts/install.sh

# 3. Start services in Docker
poe docker-up

# 4. Start development servers
poe dev
```

**Services Running**:
- Backend API: http://localhost:8000
- Frontend: http://localhost:8501
- Crawler: http://localhost:8090
- PostgreSQL: localhost:5432
- ChromaDB: localhost:8001
- Redis: localhost:6379

## Installation Details

### Manual Setup (if not using `install.sh`)

```bash
# Create and activate virtual environment
python -m venv .venv
source .venv/bin/activate

# Install all services in development mode
pip install -e backend/ -e crawler_service/ -e frontend/ -e shared/
pip install -r requirements-dev.txt
```

### Docker Services

```bash
# Start all services
docker-compose up -d

# View logs
docker-compose logs -f

# Stop services
docker-compose down
```

## Common Development Tasks

### Testing

```bash
# Run all tests (183 tests)
poe test

# Run tests without coverage (faster)
poe test-fast

# Run tests with coverage report
poe test-cov
coverage report

# Run specific test file
pytest backend/tests/test_chat_basic.py -v

# Run specific test
pytest backend/tests/test_chat_basic.py::test_chat_endpoint -v

# Run tests matching pattern
pytest -k "chat" -v

# Debug test with breakpoint
pytest backend/tests/test_chat_basic.py -v -s
```

### Code Quality

```bash
# Check code style (no fixes)
poe lint

# Auto-format code
poe format

# Type checking
poe type-check

# Run all checks
poe check
```

### Debugging

#### Using VS Code Debugger

1. Set breakpoint in code (click left of line number)
2. Go to Run → Start Debugging (F5)
3. Select debug configuration:
   - "Python: FastAPI Backend"
   - "Python: pytest (All Tests)"
   - "Python: Crawler Service"

#### Using pdb (Python Debugger)

```python
# In your code
import pdb; pdb.set_trace()

# Or use breakpoint() (Python 3.7+)
breakpoint()
```

Then interact with debugger:
```
(Pdb) n          # next line
(Pdb) s          # step into
(Pdb) c          # continue
(Pdb) l          # list code
(Pdb) p var      # print variable
(Pdb) pp locals()# pretty print locals
(Pdb) q          # quit
```

#### Viewing Logs

```bash
# Backend logs
docker-compose logs -f api

# Crawler logs
docker-compose logs -f crawler

# All services
docker-compose logs -f
```

## Project Structure

```
rag-search/
├── backend/
│   ├── src/backend/          # API service code
│   │   ├── routes/           # API endpoints
│   │   ├── query_engine/     # RAG logic
│   │   ├── cache/            # Caching strategies
│   │   ├── models.py         # Database models
│   │   └── api_server.py     # FastAPI app
│   ├── tests/                # Test files (183 tests)
│   ├── pyproject.toml        # Service metadata
│   ├── requirements.txt      # Runtime deps
│   └── Dockerfile            # Container config
│
├── crawler_service/
│   ├── src/crawler_service/  # Crawler code
│   │   ├── crawler.py        # Web crawling
│   │   ├── chunker.py        # Document chunking
│   │   ├── db_manager.py     # ChromaDB/embeddings
│   │   └── app.py            # FastAPI app
│   ├── tests/                # Test files
│   ├── pyproject.toml
│   ├── requirements.txt
│   └── Dockerfile
│
├── frontend/
│   ├── src/frontend/
│   │   └── main.py           # Streamlit app
│   ├── tests/
│   ├── pyproject.toml
│   ├── requirements.txt
│   └── Dockerfile
│
├── shared/
│   ├── src/rag_utils/        # Shared code
│   │   └── logging_config.py
│   ├── tests/
│   ├── pyproject.toml
│   └── requirements.txt
│
├── docs/                      # Documentation
├── scripts/                   # Dev scripts
├── .vscode/                   # VS Code settings
├── docker-compose.yml         # Multi-service
├── pyproject.toml             # Root config
├── conftest.py                # Pytest config
└── requirements-dev.txt       # Dev dependencies
```

## Adding Features

### Workflow

1. **Create feature branch**
   ```bash
   git checkout -b feature/my-feature
   ```

2. **Make changes**
   - Add code in appropriate service
   - Add tests for new functionality
   - Update docstrings

3. **Test locally**
   ```bash
   poe test
   poe lint
   poe type-check
   ```

4. **Verify in Docker**
   ```bash
   poe docker-up
   # Test end-to-end
   poe docker-down
   ```

5. **Commit and push**
   ```bash
   git add .
   git commit -m "feat: describe your feature"
   git push origin feature/my-feature
   ```

### Code Style Guidelines

Follow `.github/copilot-instructions.md` conventions:

- **Functional programming**: Prefer pure functions, minimize side effects
- **Type hints**: All function signatures must have types
- **Docstrings**: Document public functions
- **McCabe complexity**: Keep functions under 5 complexity
- **Line length**: Max 120 characters (enforced by Ruff)
- **File size**: Keep under 300-500 lines

Example:

```python
def process_document(
    content: str,
    chunk_size: int = 256,
) -> list[dict[str, Any]]:
    """
    Process document into semantic chunks.

    Args:
        content: Raw document text
        chunk_size: Target chunk size in tokens

    Returns:
        List of chunk dicts with text and metadata

    Raises:
        ValueError: If chunk_size < 50
    """
    if chunk_size < 50:
        raise ValueError("chunk_size must be >= 50")

    # Implementation...
    return chunks
```

## Working with Dependencies

### Adding a Dependency

1. **Add to service `requirements.txt`**
   ```
   numpy>=1.24.0,<2.0
   ```

2. **Add to service `pyproject.toml`**
   ```toml
   [project]
   dependencies = [
       "numpy>=1.24.0,<2.0",
   ]
   ```

3. **Reinstall**
   ```bash
   pip install -r requirements-dev.txt
   ```

4. **Verify tests pass**
   ```bash
   poe test
   ```

### Checking Dependency Security

```bash
# Install safety
pip install safety

# Check for known vulnerabilities
safety check
```

## Database Migrations

PostgreSQL schemas are managed via SQLAlchemy models in `backend/src/backend/models.py`.

To update schema:

1. **Modify model in `models.py`**
   ```python
   class AgentDB(Base):
       __tablename__ = "agents"
       new_column = Column(String, nullable=True)  # New column
   ```

2. **Clear local database** (dev only)
   ```bash
   docker-compose exec db psql -U rag -d rag -c "DROP SCHEMA public CASCADE; CREATE SCHEMA public;"
   ```

3. **Restart services**
   ```bash
   poe docker-down
   poe docker-up
   ```

## Performance Profiling

### Using cProfile

```python
import cProfile
import pstats

pr = cProfile.Profile()
pr.enable()

# Code to profile
result = expensive_function()

pr.disable()
stats = pstats.Stats(pr)
stats.sort_stats('cumulative')
stats.print_stats(20)  # Top 20 functions
```

### Using Py-Spy

```bash
# Install
pip install py-spy

# Profile running process
py-spy record -o profile.svg -- python -m pytest
```

## Documentation

### Building Docs

Most documentation is in `docs/` directory:
- `ARCHITECTURE.md` - System design
- `API.md` - API reference
- `SERVICES.md` - Service details
- `DEPENDENCIES.md` - Dependency info

### Updating Docstrings

Use Google-style docstrings:

```python
def function(param1: str, param2: int) -> bool:
    """
    Brief description.

    Longer description if needed. This is a good place
    to explain the function's purpose and behavior.

    Args:
        param1: Description of param1
        param2: Description of param2

    Returns:
        Description of return value

    Raises:
        ValueError: When validation fails
        RuntimeError: When operation fails

    Example:
        >>> result = function("test", 42)
        >>> print(result)
        True
    """
```

## Troubleshooting

### PostgreSQL Connection Issues

```bash
# Check if running
docker-compose ps db

# View logs
docker-compose logs db

# Restart
docker-compose restart db
```

### ChromaDB Errors

```bash
# Check collection exists
docker-compose exec chroma curl http://localhost:8000/api/v1/collections

# Clear and restart
docker-compose exec chroma rm -rf /data
docker-compose restart chroma
```

### Tests Hanging

```bash
# Check for stuck processes
ps aux | grep pytest

# Kill and restart
pkill -f pytest
poe test
```

### Import Errors

```bash
# Reinstall in dev mode
pip install -e backend/ -e crawler_service/ -e frontend/ -e shared/

# Clear cache
poe clean
```

## Environment Variables

Create `.env` file in project root:

```bash
# LLM Configuration
OLLAMA_BASE_URL=http://localhost:11434
DEFAULT_LLM_MODEL=qwen2.5:0.5b

# Database
DATABASE_URL=postgresql+psycopg://rag:ragpassword@localhost:5432/rag

# API Configuration
API_HOST=0.0.0.0
API_PORT=8000

# Cache
REDIS_HOST=localhost
REDIS_PORT=6379

# Observability
OPENTELEMETRY_ENABLED=0
```

## CI/CD (Future)

When CI/CD is added, it will:
- Run `poe test` on pull requests
- Check `poe lint`
- Verify `poe type-check`
- Build Docker images
- Deploy to staging on merge

## Resources

- [FastAPI Documentation](https://fastapi.tiangolo.com/)
- [SQLAlchemy ORM](https://docs.sqlalchemy.org/)
- [ChromaDB API](https://docs.trychroma.com/)
- [Pytest Documentation](https://docs.pytest.org/)
- [Ruff Linter](https://github.com/astral-sh/ruff)
- [Poe Task Runner](https://poethepoet.natn.io/)

---

**Last Updated**: December 7, 2025
