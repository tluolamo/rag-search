# RAG Search Project Rules

## Environment & Package Management
- Use **uv** for package and environment management (UV workspace with 4 members)
- Always activate `.venv` before executing Python or pip commands
- Install all services: `poe install` (recommended) or `./scripts/install.sh`
- Install packages with: `uv pip install <package>`
- Local environment: `.venv/` folder
- Runtime deps per service: `backend/pyproject.toml`, `crawler_service/pyproject.toml`, `frontend/pyproject.toml`
- Dev tools in root: `pyproject.toml`

## Directory Structure
- **Source code**: `backend/src/backend/`, `crawler_service/src/crawler_service/`
- **Tests**: `backend/tests/`, `crawler_service/tests/` (outside src/)
- **Shared code**: `shared/` (logging_config.py)
- **pyproject.toml**: Configures pythonpath for imports

## Testing
- **Run all checks**: `poe check` (linting, type-check, audit-deps, tests in ~10s)
- **Run all tests**: `poe test` (from root, unified coverage, 183 tests with coverage report)
- **Backend tests**: `pytest backend/tests/ -v`
- **Crawler tests**: `pytest crawler_service/tests/ -v`
- **Coverage target**: 85%+ (current: 83.88%, acceptable baseline)
- **Test isolation**: All external services mocked (ChromaDB, LiteLLM, Crawler)
- After code changes, always run `poe check` to ensure all checks pass
- Individual checks: `poe lint`, `poe format`, `poe type-check`, `poe audit-deps`

## Code Quality
- **Linting**: `poe lint` (ruff check with McCabe max-complexity=5, functional coding rules)
- **Formatting**: `poe format` (black formatting)
- **Type checking**: `poe type-check` (mypy, configured in pyproject.toml)
- **Security audit**: `poe audit-deps` (pip-audit, checks for known CVEs, ~1s)
- **File length**: `python scripts/check_file_length.py` (max 500 lines per file)
- **Dead code**: `poe unused` (vulture with 80%+ confidence, optional with .vultureignore)

## Functional Programming Principles
- **Pure functions**: Prefer functions without side effects
- **Immutable data**: Use tuples, frozensets for test data and constants
- **Extract constants**: No magic numbers, use named constants
- **McCabe complexity**: Max complexity = 5, extract helper functions
- **Function length**: Keep under 50 lines, use early returns
- **File length**: Max 500 lines per file (enforced by check_file_length.py)
- **Avoid classes**: Use module-level functions unless state management needed
- **Type hints**: Required for all function signatures
- **Docstrings**: Document all public functions

## Security
- **CVE Scanning**: Run `poe audit-deps` before committing (pip-audit, ~1s, no network required)
- **Known vulnerabilities**: As of latest audit: None found ✅
- **Dependency pinning**: Critical security patches pinned in service pyproject.toml files
- **Current versions**: transformers 4.57.3, urllib3 2.6.0 (security patched)
- **Monitoring**: GitHub Dependabot automatic security PRs, GitHub Actions CI scanning

## Docker & Deployment
- **Build services**: `docker-compose build` (all 4 services)
- **Start services**: `docker-compose up -d` or `poe docker-up`
- **Stop services**: `docker-compose down` or `poe docker-down`
- **Images**: rag-search-api, rag-search-crawler, rag-search-frontend, rag-search-mocksite
- **Base images**: Python 3.12-slim (optimized), multi-stage builds

## Key Architecture Patterns
- **Modular design**: Clean separation of concerns (parsing, chunking, storage)
- **Functional APIs**: db_manager.py, markdown_parser.py use pure functions
- **Helper extraction**: Complex functions split into focused helpers
- **Repository pattern**: Separate query building from execution
