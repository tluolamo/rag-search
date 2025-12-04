# Dependencies

Complete overview of RAG Search dependencies and how to manage them.

## Dependency Structure

Dependencies are organized by service to keep each container minimal:

```
rag-search/
├── backend/requirements.txt        # Backend runtime deps
├── crawler_service/requirements.txt# Crawler runtime deps
├── frontend/requirements.txt       # Frontend runtime deps
├── shared/requirements.txt         # Shared utilities deps
└── requirements-dev.txt            # All dev tools (local only)
```

## Backend Dependencies

**Location**: `backend/requirements.txt`

### Core Framework
- **fastapi** - Modern async web framework
- **uvicorn[standard]** - ASGI server
- **pydantic** - Data validation
- **pydantic-settings** - Configuration management

### Database & Persistence
- **sqlalchemy** - SQL toolkit and ORM
- **psycopg[binary]** - PostgreSQL adapter
- **alembic** - Database migrations (future)

### RAG & ML
- **chromadb** - Vector database client
- **sentence-transformers** - Embedding models
- **tiktoken** - Token counting for OpenAI models
- **litellm** - LLM abstraction layer (Ollama, OpenAI, Anthropic)
- **llm-guard** - Prompt injection detection

### Caching & Performance
- **redis** - In-memory cache
- **httpx** - Async HTTP client

### Observability
- **opentelemetry-sdk** - Core telemetry SDK
- **opentelemetry-exporter-otlp** - OTLP exporter
- **opentelemetry-instrumentation-fastapi** - FastAPI instrumentation
- **opentelemetry-instrumentation-httpx** - HTTPX instrumentation

### Utilities
- **python-dotenv** - Load .env files
- **python-multipart** - Multipart form parsing

## Crawler Service Dependencies

**Location**: `crawler_service/requirements.txt`

### Web Crawling
- **httpx** - Async HTTP requests
- **beautifulsoup4** - HTML parsing
- **markdownify** - HTML to Markdown conversion

### Document Processing
- **mistletoe** - Markdown AST parser
- **chromadb** - Vector storage

### ML
- **sentence-transformers** - Text embeddings

### Framework & Database
- **fastapi** - Web framework
- **uvicorn[standard]** - ASGI server
- **sqlalchemy** - ORM
- **psycopg[binary]** - PostgreSQL

### Configuration
- **pydantic** - Data validation
- **pydantic-settings** - Configuration

## Frontend Dependencies

**Location**: `frontend/requirements.txt`

### UI Framework
- **streamlit** - Web UI framework

### API & Data
- **httpx** - HTTP client
- **pydantic** - Data validation

## Shared Utilities

**Location**: `shared/requirements.txt`

Currently minimal. Future expansion planned for:
- Common types
- Exception hierarchy
- Database utilities
- API clients

## Development Dependencies

**Location**: `requirements-dev.txt`

### Testing
- **pytest** - Testing framework
- **pytest-asyncio** - Async test support
- **pytest-cov** - Coverage reporting
- **pytest-mock** - Mocking utilities

### Code Quality
- **ruff** - Fast Python linter and formatter
- **mypy** - Static type checker
- **black** - Code formatter (via ruff)
- **vulture** - Find unused code (optional, see note below)

### Security
- **pip-audit** - Fast local security vulnerability scanning (CVE database)

> **Note on vulture**: While included in dev dependencies, it has high false-positive rates with FastAPI/SQLAlchemy. Available as `poe unused` but not run in automatic checks. Use `poe audit-deps` for security scanning instead.

### Task Runner
- **poethepoet** - Task runner

## Version Constraints

### Pinning Strategy

**Development**: Use approximate versions
```txt
fastapi>=0.100.0,<1.0
```

**Production**: Use exact versions (via uv)
```bash
uv pip compile requirements.txt --output-file requirements.lock
```

### Python Version

All services target: **Python 3.12+**

Reasoning:
- Latest stable features
- Type hint improvements
- Performance optimizations
- Better error messages

## Adding Dependencies

### Step 1: Choose Service

Determine which service(s) need the package:
- **Backend**: API logic, query engine
- **Crawler**: Document processing
- **Frontend**: UI components
- **Shared**: Utilities used by multiple services

### Step 2: Update requirements.txt

Add to `{service}/requirements.txt`:

```
# Before
fastapi>=0.100.0,<1.0

# After (add new package)
fastapi>=0.100.0,<1.0
new-package>=1.0.0,<2.0
```

### Step 3: Update pyproject.toml

Add to `{service}/pyproject.toml` in dependencies array:

```toml
[project]
dependencies = [
    "fastapi>=0.100.0,<1.0",
    "new-package>=1.0.0,<2.0",
]
```

### Step 4: Reinstall

```bash
pip install -r requirements-dev.txt
```

### Step 5: Test

```bash
poe test
poe lint
poe type-check
```

## Removing Unused Dependencies

### Find Unused Packages

```bash
# Install vulture
pip install vulture

# Find unused imports
vulture backend/src/backend/**/*.py
```

### Remove Unused

1. Remove import from code
2. Remove from `requirements.txt`
3. Remove from `pyproject.toml`
4. Test: `poe test`

## Dependency Vulnerabilities

### Security Scanning

Use `pip-audit` for fast, local CVE scanning:

```bash
# Run security audit (part of poe check)
poe audit-deps

# Or run directly
pip-audit
```

**Why pip-audit?**
- ✅ Fast (< 1 second)
- ✅ Local, no network required
- ✅ Uses OSV database
- ✅ Clear output
- ✅ Integrated in `poe check`

**Continuous Monitoring**:
- GitHub Dependabot automatically scans releases
- Submits PRs for vulnerability fixes

### Updating for Security

```bash
# See security audit output
poe audit-deps

# Show outdated packages
pip list --outdated

# Update specific package to fix CVE
pip install --upgrade package-name==X.Y.Z

# Regenerate lock file
uv lock
```

## Large Dependencies

### Why Large?

Some packages are essential but large:

| Package | Size | Reason | Alternative |
|---------|------|--------|-------------|
| torch | 500MB+ | Deep learning (optional) | - |
| transformers | 300MB+ | Hugging Face models | - |
| sentence-transformers | 100MB+ | SBERT models | - |
| chromadb | 50MB+ | Vector DB client | - |

### Reducing Image Size

**For production**: Use multi-stage Docker builds

```dockerfile
# Stage 1: Builder
FROM python:3.12 as builder
RUN pip install --user -r requirements.txt

# Stage 2: Runtime (slim base)
FROM python:3.12-slim
COPY --from=builder /root/.local /root/.local
```

Result: ~500MB images instead of 2GB+

## Dependency Graph

### Backend Dependencies
```
fastapi
├── pydantic
├── uvicorn
│   └── httptools
├── sqlalchemy
│   └── greenlet
└── chromadb
    ├── sentence-transformers
    │   ├── torch
    │   ├── sklearn
    │   └── transformers
    │       └── huggingface-hub
    └── hnswlib
```

### Crawler Dependencies
```
fastapi (shared)
├── beautifulsoup4
├── markdownify
│   └── html2text
└── sentence-transformers (shared)
```

## Best Practices

### Dependency Management

1. **Keep dependencies up-to-date** - Regular security updates
2. **Minimize dependencies** - Remove unused packages
3. **Pin versions** - Reproducible builds
4. **Document choices** - Why was this package chosen?
5. **License compliance** - Permissive licenses (MIT, Apache 2.0)

### Choosing Packages

Criteria for selecting dependencies:

- ✅ Active maintenance (recent commits)
- ✅ Popular usage (thousands of downloads)
- ✅ Good documentation
- ✅ Permissive license
- ✅ Type hints support
- ✅ No excessive dependencies

### Avoiding

- ❌ Abandoned packages (no updates in 2+ years)
- ❌ GPL licensed packages
- ❌ Packages with many transitive dependencies
- ❌ Packages without type hints (when possible)

## Migration Guide

### Upgrading Major Version

Example: FastAPI 0.100 → 1.0

1. **Review changelog**
   - Breaking changes?
   - New features?
   - Migration guide available?

2. **Update constraint**
   ```
   fastapi>=0.100.0,<1.0  →  fastapi>=1.0.0,<2.0
   ```

3. **Fix breaking changes**
   - Update imports
   - Update API usage

4. **Test thoroughly**
   ```bash
   poe test
   poe type-check
   ```

5. **Update other packages** that depend on the upgraded package

## Dependency Audit

### Regular Audit (Monthly)

```bash
# Check for vulnerabilities
poe audit-deps

# Check for outdated packages
pip list --outdated

# Full code quality check (includes security audit)
poe check
```

### Code Quality Checks

Run before committing:

```bash
# All checks: format, lint, type-check, security audit, tests
poe check

# Individual checks
poe format-check      # Check formatting
poe lint              # Lint code
poe type-check        # Type checking
poe audit-deps        # Security vulnerabilities
poe test-fast         # Quick tests

# Optional: Find unused code
poe unused            # Vulture scan (high false-positive rate)
```

### Automated Tools

- **GitHub Dependabot**: Automatic dependency security updates
- **GitHub Actions**: CI/CD runs `poe check` on all PRs
- **Pre-commit**: Local hooks (configured in `.pre-commit-config.yaml`)

---

**Last Updated**: December 7, 2025
