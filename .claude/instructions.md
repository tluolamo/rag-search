<!-- Claude AI Instructions — rag-search -->

# Claude AI Instructions — rag-search

This file provides Claude-specific guidance for working in the rag-search repository. Use alongside `.github/copilot-instructions.md` for comprehensive AI agent context.

## Quick Context

**Project:** RAG Search - Retrieval-Augmented-Generation documentation chat system  
**Tech Stack:** Python 3.12, FastAPI, Streamlit, ChromaDB, Ollama LLM  
**Structure:** UV monorepo with 4 services (backend, crawler_service, frontend, shared)  
**Status:** Production-ready, all tests passing (183/183), zero known vulnerabilities

## Key Operating Principles

### 1. Always Verify Before Acting
- Check file contents before editing (use read_file tool)
- Search for existing patterns before adding new code (use grep_search or semantic_search)
- Review error messages fully before proposing solutions
- Confirm test results before marking tasks complete

### 2. Prioritize Testing
- Run `poe check` after any code changes (validates all: lint, type, audit, tests in ~10s)
- Run `poe test` for full coverage before major changes
- Mock external services properly - never rely on live Ollama, ChromaDB, or external APIs
- Aim for 85%+ test coverage; current: 83.88% (acceptable baseline)

### 3. Security-First Approach
- Always run `poe audit-deps` before committing (pip-audit, ~1s, local, no network)
- Current status: No known vulnerabilities found ✅
- Transitive dependencies pinned: transformers 4.57.3, urllib3 2.6.0
- Document any dependency changes with CVE justification

### 4. Code Quality Standards
- Max McCabe complexity: 5 (enforced by ruff)
- Max function length: 50 lines (use early returns to reduce nesting)
- Max file length: 500 lines (use check_file_length.py to verify)
- Always use type hints on function signatures
- Prefer pure functions without side effects

## Workflow for Common Tasks

### Adding a New Feature
1. Read related source files to understand patterns
2. Check existing tests for similar functionality
3. Write code following functional programming principles
4. Add unit tests (aim for 85%+ coverage)
5. Run `poe check` - must pass all checks
6. Update docs if needed
7. Submit for review

### Fixing a Bug
1. Reproduce with failing test case if possible
2. Identify root cause (read full error context)
3. Make minimal targeted fix
4. Verify fix passes all tests: `poe check`
5. Document fix in PR description
6. Consider edge cases and add regression tests

### Refactoring Code
1. Ensure tests pass before refactoring: `poe test`
2. Extract functions to reduce complexity
3. Keep functions under 50 lines
4. Maintain or improve test coverage
5. Run full check suite: `poe check`
6. Update docstrings if interface changes

### Updating Dependencies
1. Check current CVE status: `poe audit-deps`
2. Update in appropriate pyproject.toml (backend, crawler_service, or root)
3. Regenerate uv.lock: `uv lock`
4. Run `poe check` to verify compatibility
5. Document reason for update (security patch, feature need, etc.)
6. Test Docker builds if infrastructure changes

## Tool-Specific Guidance

### When to Use Which Tool
| Task | Tool | Example |
|------|------|---------|
| Search for code pattern | grep_search or semantic_search | "Find where ChromaDB collection is created" |
| Read configuration | read_file | "Check backend/config.py for default settings" |
| Make code changes | replace_string_in_file or edit_notebook_file | "Update test count in docs" |
| Run commands | run_in_terminal | "Execute poe check" |
| Verify syntax | mcp_pylance_mcp_s_pylanceSyntaxErrors | "Check if Python code is valid" |
| Run Python snippets | mcp_pylance_mcp_s_pylanceRunCodeSnippet | "Execute and show output" |

### Important Tool Constraints
- **read_file**: Always specify exact line ranges; use large ranges to get context
- **replace_string_in_file**: Include 3-5 lines of context before/after; must match exactly
- **multi_replace_string_in_file**: Use when making multiple independent changes (more efficient)
- **run_in_terminal**: Chain commands with `&&` on one line when possible
- **grep_search**: Set isRegexp=true if using regex patterns
- **manage_todo_list**: Use for complex multi-step tasks (mark in-progress before starting)

## Project-Specific Patterns

### Security & Credentials
- Never hardcode API keys or credentials
- Use environment variables (e.g., OPENAI_API_KEY)
- Mock external services in tests (ChromaDB, LiteLLM, Ollama)
- Use service-specific config classes (e.g., OllamaConfig in backend/config.py)

### File Organization
- Source code uses src/ layout: `backend/src/backend/`, `crawler_service/src/crawler_service/`
- Tests live outside src: `backend/tests/`, `crawler_service/tests/`
- Shared utilities: `shared/src/rag_utils/`
- Configuration: `backend/config.py`, `crawler_service/config.py`

### Semantic Chunking (Critical!)
- **DO NOT** strip Markdown headings before chunking
- Chunker expects headings to create semantically meaningful chunks
- Metadata includes: `heading`, `heading_level`, `heading_path`, `parent_h1..parent_hN`
- Preprocessing happens in markdown_parser.py (not chunker.py)

### Testing Approach
- All external services must be mocked (ChromaDB, LiteLLM, web crawlers)
- Use conftest.py fixtures for common test setup
- Test isolation means each test is independent
- Current test suite: 183 tests across backend + crawler_service

### Docker & Deployment
- Multi-stage builds in Dockerfiles (optimized)
- Base images: Python 3.12-slim, nginx:alpine
- Services: api (FastAPI), crawler (ingestion), frontend (Streamlit), mocksite (test fixtures)
- All services build successfully: `docker-compose build`

## Decision-Making Framework

### When to Refactor vs. Fix
- **Fix**: Bug with clear root cause, minimal change needed
- **Refactor**: Code complexity > 5 (McCabe), function > 50 lines, or file > 300 lines
- Always verify tests pass before and after

### When to Add a Dependency
- Prefer lightweight libraries with permissive licenses (MIT, Apache 2.0)
- Avoid GPL-licensed packages
- Always check CVEs: `poe audit-deps` after adding
- Document rationale for new dependencies

### When to Update Documentation
- After any behavior change: Update .github/copilot-instructions.md or docs/
- After dependency changes: Note in docs/DEPENDENCIES.md
- After architecture changes: Update MONOREPO_REFACTOR.md or MIGRATION.md
- Keep inline code comments for non-obvious logic (why, not what)

## Common Gotchas & Solutions

| Issue | Root Cause | Solution |
|-------|-----------|----------|
| Headings missing from chunks | Markdown stripped before chunking | Keep headings in markdown_parser.py output |
| Embeddings slow | SentenceTransformer model first download | Cache model after first load, avoid reloads |
| ChromaDB collection error | Missing collection in db | Code catches exception; tests should handle empty collections |
| Tests hang | External service mocking incomplete | Mock all Ollama, ChromaDB, and crawler calls |
| Import errors | Wrong pythonpath setup | Check pyproject.toml, activate .venv, use src/ layout |
| Type checking fails | Untyped functions in codebase | Add type hints to all function signatures |

## Documentation Standards

### Docstrings (All Public Functions)
```python
def retrieve_documents(query: str, top_k: int = 5) -> list[dict]:
    """Retrieve semantically similar documents from vector store.
    
    Args:
        query: Search query text
        top_k: Maximum number of documents to return
        
    Returns:
        List of documents with scores, sorted by relevance
        
    Raises:
        ChromaDBError: If collection query fails
    """
```

### Code Comments (Optimize for Why, Not What)
```python
# Split on headings to preserve semantic structure (why)
# NOT: Split document into chunks (what - obvious from code)

# Retry with exponential backoff for transient network errors
for attempt in range(max_retries):
    ...
```

### File Headers (New Files)
```python
"""Module purpose and public APIs.

This module handles [domain], specifically [key responsibilities].

Key classes/functions:
    - function_name: What it does
    - ClassName: What it manages

Example:
    >>> result = function_name(arg)
    >>> assert result is not None
"""
```

## Performance Considerations

### Known Performance Characteristics
- **Embedding generation**: Slow first time (model download), then cached
- **Tests**: Full suite runs in ~13s (with coverage), fast without coverage
- **poe check**: ~10 seconds (all checks: lint, type, audit, tests)
- **pip-audit**: ~1 second (local, no network)
- **Docker builds**: ~2-5 minutes first time (downloads base images), cached after

### Optimization Opportunities
- Use list comprehensions over loops (more efficient)
- Batch embedding generation when possible
- Cache frequently accessed data (ChromaDB queries)
- Consider async/await for I/O-heavy operations (already in place for FastAPI)

## Escalation / Help Procedures

### If Tests Fail After Changes
1. Run `poe test` to see full error context
2. Check if external services need mocking
3. Review test isolation assumptions
4. Check recent dependency changes
5. Ask for help with specific error message

### If Type Checking Fails
1. Run `poe type-check` to see full mypy output
2. Add type hints to function signature
3. Check imports are correct
4. Review mypy config in pyproject.toml
5. Consider TypedDict for complex dicts

### If Coverage Below 85%
1. Identify uncovered lines: Check coverage/coverage.json
2. Add test cases for critical paths
3. Consider if uncovered code is actually needed
4. Review test strategy for mock completeness
5. Current baseline: 83.88% (acceptable - matches pre-refactor)

## Resources & References

### Key Files to Reference
- `.github/copilot-instructions.md` - Primary AI agent instructions
- `.amazonq/rules/ProjectRules.md` - Project rules (this file)
- `MIGRATION.md` - Security fixes and tooling changes
- `MONOREPO_REFACTOR.md` - Architecture and Phase status
- `docs/DEPENDENCIES.md` - Dependency management workflow
- `README.md` - User-facing project documentation

### Command Quick Reference
```bash
poe check              # All checks (lint, type, audit, tests) ~10s
poe test               # Full test suite with coverage
poe lint               # Ruff linting
poe format             # Black formatting
poe type-check         # mypy type checking
poe audit-deps         # pip-audit CVE scan
poe install            # Install all services with uv
poe docker-up          # Start Docker services
poe docker-down        # Stop Docker services
poe serve              # Run backend API
poe streamlit          # Run frontend
```

### External Services
- **Ollama**: http://localhost:11434 (local LLM)
- **ChromaDB**: ./backend/db/chroma_db (local persistent storage)
- **GitHub Dependabot**: Automatic security PRs
- **GitHub Actions**: CI/CD security scanning

---

## Checklist Before Submitting Code

- [ ] Ran `poe check` - all passed
- [ ] Added/updated tests (85%+ coverage)
- [ ] Updated docstrings for new/changed functions
- [ ] Ran `poe audit-deps` - no new vulnerabilities
- [ ] File length ≤ 500 lines (McCabe complexity ≤ 5)
- [ ] Updated documentation if behavior changed
- [ ] No hardcoded credentials or secrets
- [ ] All external services properly mocked in tests
- [ ] Code follows functional programming principles

---

**Last Updated:** Phase 6 Completion (Dec 7, 2025)  
**Status:** Production-ready, all systems ✅  
**Next Review:** Quarterly or after major dependency updates
