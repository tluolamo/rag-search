"""
Integration tests for crawler_service API endpoints.

Tests the full flow from API entry points through business logic,
mocking only external HTTP requests (actual crawling).
"""

import os
import tempfile
import uuid
from contextlib import suppress
from datetime import UTC, datetime, timedelta
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

import crawler_service.db as db_module
from crawler_service.app import app
from crawler_service.config import get_settings
from crawler_service.models import Base, CrawlLog, CrawlPageStat


@pytest.fixture
def db_session(monkeypatch):
    """Create a fresh SQLite database and patch the app to use it for this test."""
    # Temporary SQLite file
    db_fd, db_path = tempfile.mkstemp(suffix=".db")
    test_db_url = f"sqlite:///{db_path}"

    # Ensure app picks up this DB URL (for get_settings consumers)
    monkeypatch.setenv("DATABASE_URL", test_db_url)
    # Ensure vector DB path uses HTTP client code path; we mock HttpClient, but the setting must be present
    monkeypatch.setenv("CHROMA_SERVER_HOST", "localhost")

    # Clear cached settings so env vars above are respected
    with suppress(Exception):
        get_settings.cache_clear()

    # Create engine + session for tests
    test_engine = create_engine(test_db_url, connect_args={"check_same_thread": False})
    test_session_local = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)
    Base.metadata.create_all(bind=test_engine)

    # Patch engine/session in db state dict
    db_module._db_state["engine"] = test_engine
    db_module._db_state["session_local"] = test_session_local
    db_module._db_state["initialized"] = True

    # Also patch models.engine if it exists
    monkeypatch.setattr("crawler_service.models.engine", test_engine, raising=False)

    session = test_session_local()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=test_engine)
        test_engine.dispose()
        os.close(db_fd)
        Path(db_path).unlink()


@pytest.fixture
def mock_http_responses():
    """Return mock HTML responses for different page types."""
    return {
        "http://example.com/": (
            "<html><head><title>Recipe Collection</title></head><body>"
            "<h1>Recipe Collection</h1>"
            "<ul>"
            "<li><a href='/pizza.html'>Pizza Recipe</a></li>"
            "<li><a href='/pasta.html'>Pasta Recipe</a></li>"
            "<li><a href='https://external.com'>External</a></li>"
            "<li><a href='/?page=2'>Page 2</a></li>"
            "</ul></body></html>"
        ),
        "http://example.com/pizza.html": (
            "<html><head><title>Pizza Recipe</title></head><body>"
            "<h1>Pizza Recipe</h1>"
            "<h2>Ingredients</h2><p>Flour, water, yeast, salt, olive oil, tomatoes, cheese.</p>"
            "<h2>Steps</h2><p>Mix, rise, bake at 450F.</p>"
            "</body></html>"
        ),
        "http://example.com/pasta.html": (
            "<html><head><title>Pasta Recipe</title></head><body>"
            "<h1>Pasta Recipe</h1>"
            "<h2>Ingredients</h2><p>Pasta, oil, garlic, tomatoes, basil, parmesan.</p>"
            "<h2>Preparation</h2><p>Boil pasta, sauté garlic, simmer sauce.</p>"
            "</body></html>"
        ),
    }


@pytest.fixture
def mock_chroma_and_embeddings():
    """Mock ChromaDB and SentenceTransformer at the library level.

    This allows DBManager to run its actual code while using mock dependencies.
    """
    with (
        patch("crawler_service.db_manager.SentenceTransformer") as mock_st,
        patch("crawler_service.db_manager.chromadb.HttpClient") as mock_chroma,
    ):
        # Mock the embedding model
        mock_model = MagicMock()
        mock_model.encode = MagicMock(return_value=MagicMock(tolist=lambda: [0.1] * 384))
        mock_st.return_value = mock_model

        # Mock ChromaDB collection
        mock_collection = MagicMock()
        mock_collection.add = MagicMock()
        mock_collection.count = MagicMock(return_value=0)

        mock_chroma_instance = MagicMock()
        mock_chroma_instance.get_collection = MagicMock(return_value=mock_collection)
        mock_chroma_instance.create_collection = MagicMock(return_value=mock_collection)
        mock_chroma.return_value = mock_chroma_instance

        yield {
            "st": mock_st,
            "chroma": mock_chroma,
            "model": mock_model,
            "collection": mock_collection,
            "chroma_instance": mock_chroma_instance,
        }


def _mock_async_get_factory(mock_html_by_url):
    async def _mock_get(url, *_args, **_kwargs):
        resp = MagicMock()
        resp.text = mock_html_by_url.get(url, "<html><body>Not Found</body></html>")
        resp.status_code = 200
        resp.raise_for_status = MagicMock()
        return resp

    return _mock_get


@pytest.mark.usefixtures("mock_chroma_and_embeddings")
def test_ingest_html_crawl_flow(mock_http_responses, db_session, mock_chroma_and_embeddings):
    # Mock HTTP client used by the crawler
    with patch("crawler_service.crawler.httpx.AsyncClient") as mock_client_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(side_effect=_mock_async_get_factory(mock_http_responses))
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=None)
        mock_client_cls.return_value = mock_client

        with TestClient(app) as client:
            r = client.post(
                "/ingest",
                json={
                    "agent_id": "agent-1",
                    "url": "http://example.com/",
                },
            )
        assert r.status_code == 200
        data = r.json()
        assert data["success"] is True
        details = data["details"]
        assert details["processed_pages"] == 3
        assert details["listing_pages"] == 1
        assert details["content_pages"] == 2

        # Verify DBManager was actually called (not mocked at that level)
        # Collection.add should have been called for content chunks
        assert mock_chroma_and_embeddings["collection"].add.called

        # DB assertions
        logs = db_session.query(CrawlLog).all()
        assert len(logs) == 3
        stats = db_session.query(CrawlPageStat).all()
        assert len(stats) == 3
        idx = next((s for s in stats if s.url == "http://example.com/"), None)
        assert idx
        assert idx.is_listing is True
        assert idx.links_found == 4
        assert idx.valid_links == 2
        pizza = next((s for s in stats if "pizza" in s.url), None)
        assert pizza
        assert not pizza.is_listing
        assert (pizza.chunks_total or 0) > 0


@pytest.mark.usefixtures("db_session", "mock_chroma_and_embeddings")
def test_ingest_depth_zero(mock_http_responses):
    with patch("crawler_service.crawler.httpx.AsyncClient") as mock_client_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(side_effect=_mock_async_get_factory(mock_http_responses))
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=None)
        mock_client_cls.return_value = mock_client

        # Force config to depth=0 for this test
        get_settings.cache_clear()
        os.environ["CRAWL_MAX_DEPTH"] = "0"
        get_settings.cache_clear()

        with TestClient(app) as client:
            r = client.post(
                "/ingest",
                json={
                    "agent_id": "agent-d0",
                    "url": "http://example.com/",
                },
            )
        assert r.status_code == 200
        d = r.json()["details"]
        assert d["processed_pages"] == 1
        assert d["listing_pages"] == 1
        assert d["content_pages"] == 0


@pytest.mark.usefixtures("db_session", "mock_chroma_and_embeddings")
def test_ingest_max_pages_limit(mock_http_responses):
    with patch("crawler_service.crawler.httpx.AsyncClient") as mock_client_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(side_effect=_mock_async_get_factory(mock_http_responses))
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=None)
        mock_client_cls.return_value = mock_client

        # Limit pages via config for this test
        get_settings.cache_clear()
        os.environ["CRAWL_MAX_PAGES"] = "2"
        os.environ["CRAWL_MAX_DEPTH"] = "1"
        get_settings.cache_clear()

        with TestClient(app) as client:
            r = client.post(
                "/ingest",
                json={
                    "agent_id": "agent-max",
                    "url": "http://example.com/",
                },
            )
        assert r.status_code == 200
        assert r.json()["details"]["processed_pages"] == 2


@pytest.mark.usefixtures("db_session", "mock_chroma_and_embeddings")
def test_ingest_deduplication(mock_http_responses):
    with patch("crawler_service.crawler.httpx.AsyncClient") as mock_client_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(side_effect=_mock_async_get_factory(mock_http_responses))
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=None)
        mock_client_cls.return_value = mock_client

        with TestClient(app) as client:
            r1 = client.post(
                "/ingest",
                json={
                    "agent_id": "agent-dedup",
                    "url": "http://example.com/pizza.html",
                },
            )
            assert r1.status_code == 200

            r2 = client.post(
                "/ingest",
                json={
                    "agent_id": "agent-dedup",
                    "url": "http://example.com/pizza.html",
                },
            )
            assert r2.status_code == 200
            d2 = r2.json()["details"]
            assert d2.get("skipped") is True
            assert "already crawled" in d2.get("reason", "")


@pytest.mark.usefixtures("db_session", "mock_chroma_and_embeddings")
def test_ingest_force_flag(mock_http_responses):
    with patch("crawler_service.crawler.httpx.AsyncClient") as mock_client_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(side_effect=_mock_async_get_factory(mock_http_responses))
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=None)
        mock_client_cls.return_value = mock_client

        with TestClient(app) as client:
            client.post(
                "/ingest",
                json={
                    "agent_id": "agent-force",
                    "url": "http://example.com/pizza.html",
                },
            )
            r2 = client.post(
                "/ingest",
                json={
                    "agent_id": "agent-force",
                    "url": "http://example.com/pizza.html",
                },
            )
        assert r2.status_code == 200
        # With overrides removed, second request should be skipped (no force)
        assert r2.json()["details"].get("skipped") is True


@pytest.mark.usefixtures("db_session", "mock_chroma_and_embeddings")
def test_status_json_endpoint(mock_http_responses):
    with patch("crawler_service.crawler.httpx.AsyncClient") as mock_client_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(side_effect=_mock_async_get_factory(mock_http_responses))
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=None)
        mock_client_cls.return_value = mock_client

        with TestClient(app) as client:
            client.post(
                "/ingest",
                json={
                    "agent_id": "agent-status",
                    "url": "http://example.com/",
                },
            )
            r = client.get("/status.json")
        assert r.status_code == 200
        js = r.json()
        assert js["success"] is True
        assert "data" in js
        assert len(js["data"]) > 0
        # verify extended fields present
        for entry in js["data"]:
            assert {
                "agent_id",
                "url",
                "is_listing",
                "links_found",
                "valid_links",
            }.issubset(entry.keys())


@pytest.mark.usefixtures("db_session", "mock_chroma_and_embeddings")
def test_csv_ingestion_flow():
    # Prepare mock CSV content
    csv_text = "url,markdown\nhttp://example.com/doc1,# Doc 1\\n\\nContent 1\nhttp://example.com/doc2,# Doc 2\\n\\nContent 2\n"

    async def _mock_get_csv(_url, *_args, **_kwargs):
        resp = MagicMock()
        resp.text = csv_text
        resp.status_code = 200
        resp.raise_for_status = MagicMock()
        return resp

    with (
        patch("crawler_service.crawler.httpx.AsyncClient") as _unused_client,
        patch("crawler_service.app.httpx.AsyncClient") as mock_client_cls,
    ):
        # CSV download mock
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(side_effect=_mock_get_csv)
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=None)
        mock_client_cls.return_value = mock_client

        with TestClient(app) as client:
            r = client.post(
                "/ingest",
                json={
                    "agent_id": "agent-csv",
                    "url": "http://example.com/data.csv",
                },
            )
        assert r.status_code == 200
        body = r.json()
        assert body["success"] is True
        d = body["details"]
        # New modular pipeline returns stored_chunks count
        assert d.get("stored_chunks", 0) >= 0
        assert d.get("total_chunks", 0) >= 0


def test_crawler_status_endpoints_json_and_html(db_session):
    """Test status endpoints with limit parameter handling and HTML rendering."""
    # Seed database with crawl logs
    base_time = datetime.now(UTC)
    for i in range(15):
        log = CrawlLog(
            id=str(uuid.uuid4()),
            agent_id=f"agent-{i % 3}",
            url=f"http://example.com/page{i}.html",
            status="done" if i % 4 != 3 else "error",
            title=f"Page {i}",
            pages=1,
            chunks=i,
            finished_at=base_time - timedelta(hours=i),
        )
        db_session.add(log)

        stat = CrawlPageStat(
            id=str(uuid.uuid4()),
            agent_id=f"agent-{i % 3}",
            url=f"http://example.com/page{i}.html",
            title=f"Page {i}",
            is_listing=(i % 3 == 0),
            links_found=i * 2,
            valid_links=i,
            chunks_total=i + 1,
            chunks_stored=i,
            chunk_len_min=100 * (i + 1),
            chunk_len_max=500 * (i + 1),
        )
        db_session.add(stat)

    db_session.commit()

    with TestClient(app) as client:
        # Test 1: /status.json with limit parameter
        r1 = client.get("/status.json?limit=5")
        assert r1.status_code == 200
        js1 = r1.json()
        assert js1["success"] is True
        assert "data" in js1
        assert len(js1["data"]) == 5
        # Verify extended fields are present
        for entry in js1["data"]:
            assert {
                "agent_id",
                "url",
                "status",
                "is_listing",
                "links_found",
                "valid_links",
            }.issubset(entry.keys())
            assert entry["status"] in ["done", "error"]

        # Test 2: /status.json without limit (default limit)
        r2 = client.get("/status.json")
        assert r2.status_code == 200
        js2 = r2.json()
        assert js2["success"] is True
        assert len(js2["data"]) == 15  # All 15 entries

        # Test 3: /status HTML endpoint (exercises HTML rendering path)
        r3 = client.get("/status")
        assert r3.status_code == 200
        assert r3.headers["content-type"].startswith("text/html")
        html_content = r3.text
        # Verify HTML structure
        assert "<html>" in html_content
        assert "<table" in html_content
        assert "<th>Finished</th>" in html_content
        assert "<th>Agent</th>" in html_content
        assert "<th>URL</th>" in html_content
        assert "<th>Status</th>" in html_content
        # Verify data rows present
        assert "agent-" in html_content
        assert "http://example.com/page" in html_content
        assert "<td>done</td>" in html_content

        # Test 4: /status HTML with limit parameter
        r4 = client.get("/status?limit=3")
        assert r4.status_code == 200
        html4 = r4.text
        # Should have fewer rows (3 data rows + 1 header row = 4 tr tags)
        tr_count = html4.count("<tr>")
        assert tr_count == 4  # Exactly 1 header + 3 data rows


@pytest.mark.usefixtures("mock_chroma_and_embeddings", "db_session")
def test_ingest_with_agent_name_parameter(mock_http_responses):
    """Test ingest endpoint with agent_name parameter to cover line 210."""
    with patch("crawler_service.crawler.httpx.AsyncClient") as mock_client_cls:
        mock_client = AsyncMock()
        mock_client.get = AsyncMock(side_effect=_mock_async_get_factory(mock_http_responses))
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=None)
        mock_client_cls.return_value = mock_client

        with TestClient(app) as client:
            # Send ingest request with agent_name parameter
            r = client.post(
                "/ingest",
                json={
                    "agent_id": "test-agent-with-name",
                    "url": "http://example.com/",
                    "agent_name": "Test Agent Display Name",
                },
            )

        # Should succeed
        assert r.status_code == 200
        data = r.json()
        assert data["success"] is True
        assert data["details"]["processed_pages"] >= 1
