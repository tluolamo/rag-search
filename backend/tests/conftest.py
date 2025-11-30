"""
Pytest configuration and fixtures for backend API tests

NETWORK ISOLATION:
All tests are fully isolated from external services - NO real network calls are made:
- ChromaDB: Mocked at module level
- LiteLLM/Ollama: Mocked via autouse fixture
- Crawler Service: Mocked via httpx.AsyncClient
- Database: In-memory SQLite instead of PostgreSQL

Tests can run in CI/CD environments without network access.
"""

import atexit
import os
import sys
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

# Add backend src directory to sys.path for imports (must be before backend imports)
_repo_root = Path(__file__).parent.parent.parent
sys.path.insert(0, str(_repo_root / "backend" / "src"))

from backend.api_server import app  # noqa: E402
from backend.models import Base, _db_state, get_db, get_session, init_db  # noqa: E402

# Test database URL - used for all test database operations
TEST_DATABASE_URL = "sqlite:///:memory:"

# Set env vars after imports (they're read lazily by config)
os.environ.setdefault("CHROMA_SERVER_HOST", "localhost")
os.environ.setdefault("CHROMA_SERVER_HTTP_PORT", "8001")

# Test constants
DOC1 = "http://example.com/doc1"
DOC2 = "http://example.com/doc2"
MD = "test.md"
MOCK_COLLECTION_SIZE = 5
MOCK_UNIQUE_URLS = 2
MOCK_HEARTBEAT = 12345
MOCK_TOKEN_LIMIT = 8192
MOCK_COMPLETION_TOKENS = 150
MOCK_PROMPT_TOKENS = 100
MOCK_TOTAL_TOKENS = 250
HTTP_OK = 200
HTTP_BAD_REQUEST = 400
MOCK_DOCS_PROCESSED = 2
MOCK_CHUNKS_STORED = 5
NEIGHBOR_INDICES = frozenset([2, 4, 6, 8])
MOCK_DISTANCES = (0.3, 0.5, 0.7, 0.9, 1.1)

# Immutable mock data
MOCK_DOCUMENTS = (
    "This is test documentation content about features.",
    "Another chunk about capabilities and usage.",
    "Third chunk with additional details.",
    "Fourth chunk with more information.",
    "Fifth chunk for comprehensive coverage.",
)

MOCK_METADATAS = (
    {"heading": "Features", "source": MD, "source_url": DOC1, "url": DOC1, "chunk_index": 5},
    {"heading": "Usage", "source": MD, "source_url": DOC2, "url": DOC2, "chunk_index": 7},
    {"heading": "Details", "source": MD, "source_url": DOC1, "url": DOC1, "chunk_index": 3},
    {"heading": "More Info", "source": MD, "source_url": DOC2, "url": DOC2, "chunk_index": 9},
    {"heading": "Coverage", "source": MD, "source_url": DOC1, "url": DOC1, "chunk_index": 1},
)

MOCK_SOURCE_URLS = (DOC1, DOC2, DOC1, DOC2, DOC1)


def _create_mock_chroma_collection():
    """Create mock ChromaDB collection with query/get/count methods."""
    mock_collection = MagicMock()
    mock_collection.query = _mock_chroma_query
    mock_collection.get = _mock_chroma_get
    mock_collection.count = lambda: MOCK_COLLECTION_SIZE
    return mock_collection


def _mock_chroma_query(**_kwargs):
    """Mock ChromaDB query response."""
    return {
        "documents": [list(MOCK_DOCUMENTS)],
        "metadatas": [list(MOCK_METADATAS)],
        "distances": [list(MOCK_DISTANCES)],
    }


def _mock_chroma_get(**_kwargs):
    """Mock collection.get() for metadata retrieval and neighbor augmentation."""
    where = _kwargs.get("where", {})
    if "url" in where and "chunk_index" in where:
        url, chunk_idx = where["url"], where["chunk_index"]
        if chunk_idx in NEIGHBOR_INDICES:
            return {
                "documents": [f"Neighbor content for chunk {chunk_idx}"],
                "metadatas": [{"url": url, "chunk_index": chunk_idx, "heading": f"Neighbor {chunk_idx}"}],
            }
        return {"documents": [], "metadatas": []}
    return {"metadatas": [{"source_url": url} for url in MOCK_SOURCE_URLS]}


def pytest_configure(config):  # noqa: ARG001
    """Pytest hook to set up mocks before tests run."""
    # Set up ChromaDB mocks
    mock_chroma = MagicMock()
    mock_chroma.get_collection.return_value = _create_mock_chroma_collection()
    mock_chroma.delete_collection.return_value = None
    mock_chroma.list_collections.return_value = []
    mock_chroma.heartbeat.return_value = MOCK_HEARTBEAT
    patch("backend.vector_store.chromadb.HttpClient", return_value=mock_chroma).start()
    patch("backend.vector_store.get_chroma_client", return_value=mock_chroma).start()
    patch("backend.query_engine.get_chroma", return_value=mock_chroma).start()

    # Clear atexit handlers to prevent litellm's cleanup from running after logging shutdown
    # Litellm 1.80+ registers an atexit handler that causes noisy logging errors during shutdown
    # This is safe in tests since we mock all litellm calls and don't need real cleanup
    atexit._clear()


@pytest.fixture(scope="session", autouse=True)
def _init_test_db():
    """Initialize test database once for the entire session."""
    # Force reset to ensure test database initialization
    _db_state["initialized"] = False
    _db_state["engine"] = None
    _db_state["session_local"] = None
    # Initialize with StaticPool for in-memory SQLite
    init_db(database_url=TEST_DATABASE_URL)
    # Replace engine with StaticPool version for thread safety in tests
    _db_state["engine"].pool = StaticPool(_db_state["engine"].pool._creator)
    yield
    # Cleanup after all tests
    if _db_state["engine"]:
        _db_state["engine"].dispose()


@pytest.fixture
def db_session(_init_test_db) -> Generator[Session, None, None]:
    """Create a fresh database session for each test"""
    Base.metadata.create_all(bind=_db_state["engine"])
    session = get_session()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=_db_state["engine"])


@pytest.fixture
def client(db_session: Session) -> Generator[TestClient, None, None]:
    """Create a test client with overridden dependencies and mocked external calls"""

    def override_get_db():
        yield db_session

    @contextmanager
    def override_get_session():
        yield db_session

    app.dependency_overrides[get_db] = override_get_db

    with (
        patch("backend.models.get_session", side_effect=override_get_session),
        patch("backend.routes.chat.get_session", side_effect=override_get_session),
        TestClient(app) as test_client,
    ):
        yield test_client

    app.dependency_overrides.clear()


@pytest.fixture
def mock_vector_store():
    """Mock vector store operations (count, unique URLs, and delete)"""
    with (
        patch("backend.vector_store.count_collection") as mock_count,
        patch("backend.vector_store.get_unique_source_urls") as mock_unique_urls,
        patch("backend.routes.agents.vs_delete_collection") as mock_delete,
    ):
        mock_count.return_value = MOCK_COLLECTION_SIZE
        mock_unique_urls.return_value = MOCK_UNIQUE_URLS
        mock_delete.return_value = None
        yield {
            "count": mock_count,
            "unique_urls": mock_unique_urls,
            "delete": mock_delete,
        }


class _MockResponse:
    """Mock HTTP response for crawler service."""

    def __init__(self, json_data, status_code=HTTP_OK):
        self.json_data = json_data
        self.status_code = status_code

    def json(self):
        return self.json_data

    def raise_for_status(self):
        if self.status_code >= HTTP_BAD_REQUEST:
            raise Exception(f"HTTP {self.status_code}")  # noqa: TRY002, TRY003


async def _mock_crawler_get(url, *_args, **_kwargs):
    """Mock GET requests to crawler service."""
    if "/api/tags" in url:
        return _MockResponse({"models": [{"name": "llama3.2:3b"}]}, HTTP_OK)
    return _MockResponse({}, HTTP_OK)


async def _mock_crawler_post(url, *_args, **_kwargs):
    """Mock POST requests to crawler service."""
    if "/ingest" in url:
        return _MockResponse(
            {
                "success": True,
                "documents_processed": MOCK_DOCS_PROCESSED,
                "chunks_stored": MOCK_CHUNKS_STORED,
            },
            HTTP_OK,
        )
    return _MockResponse({"success": True}, HTTP_OK)


@pytest.fixture
def mock_crawler_service():
    """Mock httpx calls to crawler service"""
    with patch("httpx.AsyncClient") as mock_client_class:
        mock_client = MagicMock()
        mock_client.get = _mock_crawler_get
        mock_client.post = _mock_crawler_post
        mock_client.__aenter__.return_value = mock_client
        mock_client.__aexit__.return_value = None
        mock_client_class.return_value = mock_client
        yield mock_client


def _create_mock_response(content: str):
    """Create a mock LiteLLM response."""

    class MockChoice:
        def __init__(self, content):
            self.message = MagicMock()
            self.message.content = content

    class MockUsage:
        def __init__(self):
            self.completion_tokens = MOCK_COMPLETION_TOKENS
            self.prompt_tokens = MOCK_PROMPT_TOKENS
            self.total_tokens = MOCK_TOTAL_TOKENS

    class MockResponse:
        def __init__(self, content):
            self.choices = [MockChoice(content)]
            self.usage = MockUsage()

    return MockResponse(content)


def _get_response_content(messages) -> str:
    """Extract response content based on message content."""
    if messages and isinstance(messages, list):
        first = messages[0] if messages else {}
        content = first.get("content", "") if isinstance(first, dict) else ""
        if "Answer strictly with YES or NO" in content:
            return "YES"
    return "This is a generated answer from the LLM based on the provided context. [SOURCE: http://example.com/docs]"


@pytest.fixture(autouse=True)
def mock_litellm():
    """Mock LiteLLM acompletion and completion functions (auto-applied to all tests)"""

    async def mock_acompletion(*_args, **_kwargs):
        messages = _kwargs.get("messages") if isinstance(_kwargs.get("messages"), list) else None
        if not messages and len(_args) >= 2 and isinstance(_args[1], list):
            messages = _args[1]
        return _create_mock_response(_get_response_content(messages))

    def mock_completion_sync(*_args, **_kwargs):
        return _create_mock_response("This is a generated answer from the LLM based on the provided context.")

    def mock_get_max_tokens(_model: str):
        return MOCK_TOKEN_LIMIT

    with (
        patch("backend.query_engine.answer_gate.acompletion", side_effect=mock_acompletion),
        patch("backend.query_engine.retriever.acompletion", side_effect=mock_acompletion),
        patch("backend.query_engine.generator.acompletion", side_effect=mock_acompletion),
        patch("backend.query_engine.history_manager.acompletion", side_effect=mock_acompletion),
        patch("backend.query_engine.input_validator.acompletion", side_effect=mock_acompletion),
        patch("litellm.acompletion", side_effect=mock_acompletion),
        patch("litellm.completion", side_effect=mock_completion_sync),
        patch("litellm.get_max_tokens", side_effect=mock_get_max_tokens),
        patch("backend.query_engine.generator.get_max_tokens", side_effect=mock_get_max_tokens),
    ):
        yield mock_acompletion


@pytest.fixture
def sample_agent_data():
    """Sample agent creation data"""
    return {
        "name": "Test Agent",
        "description": "A test agent for unit tests",
        "source_url": "http://example.com/docs",
    }


@pytest.fixture
def sample_chat_request():
    """Sample chat request data"""
    return {"message": "What is the test about?", "conversation_id": None}
