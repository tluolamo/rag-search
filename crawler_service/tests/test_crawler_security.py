import os
import tempfile
from contextlib import suppress
from pathlib import Path
from typing import ClassVar

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from crawler_service.app import app
from crawler_service.config import get_settings
from crawler_service.models import Base


@pytest.fixture
def db_session(monkeypatch):
    """Create a fresh SQLite database and patch the app to use it for this test."""
    db_fd, db_path = tempfile.mkstemp(suffix=".db")
    test_db_url = f"sqlite:///{db_path}"

    # Ensure app picks up this DB URL
    monkeypatch.setenv("DATABASE_URL", test_db_url)
    monkeypatch.setenv("CHROMA_SERVER_HOST", "localhost")

    # Clear cached settings so env vars above are respected
    with suppress(Exception):
        get_settings.cache_clear()

    test_engine = create_engine(test_db_url, connect_args={"check_same_thread": False})
    test_session_local = sessionmaker(autocommit=False, autoflush=False, bind=test_engine)
    Base.metadata.create_all(bind=test_engine)

    # Patch engine/session used by modules
    monkeypatch.setattr("crawler_service.db.engine", test_engine, raising=False)
    monkeypatch.setattr("crawler_service.db.SessionLocal", test_session_local, raising=False)
    monkeypatch.setattr("crawler_service.models.engine", test_engine, raising=False)
    monkeypatch.setattr("crawler_service.app.engine", test_engine, raising=False)
    monkeypatch.setattr("crawler_service.app.SessionLocal", test_session_local, raising=False)

    session = test_session_local()
    try:
        yield session
    finally:
        session.close()
        Base.metadata.drop_all(bind=test_engine)
        test_engine.dispose()
        os.close(db_fd)
        Path(db_path).unlink()


@pytest.mark.usefixtures("db_session")
def test_ingest_rejects_non_http_url():
    with TestClient(app) as client:
        r = client.post(
            "/ingest",
            json={
                "agent_id": "agent_1",
                "url": "file:///etc/passwd",
            },
        )
        assert r.status_code == 422


@pytest.mark.usefixtures("db_session")
def test_ingest_uses_config_for_depth_and_pages(monkeypatch):
    captured = {}

    async def fake_ingest_html_url(
        agent_id, url, max_depth, *, same_domain, max_pages, force=False, embedding_model=None
    ):
        captured.update(
            {
                "agent_id": agent_id,
                "url": url,
                "max_depth": max_depth,
                "same_domain": same_domain,
                "max_pages": max_pages,
                "force": force,
                "embedding_model": embedding_model,
            }
        )
        return {"ok": True}

    monkeypatch.setattr("crawler_service.app.ingest_html_url", fake_ingest_html_url)

    with TestClient(app) as client:
        r = client.post(
            "/ingest",
            json={
                "agent_id": "agent_1",
                "url": "http://example.com/",
            },
        )
        assert r.status_code == 200
    # Expect endpoint to pass configured settings only (ignores any runtime overrides)
    s = get_settings()
    assert captured["max_depth"] == s.CRAWL_MAX_DEPTH
    assert captured["max_pages"] == s.CRAWL_MAX_PAGES
    assert captured["same_domain"] == s.CRAWL_SAME_DOMAIN
    assert captured["force"] is False


class _FakeOversizedResponse:
    """Mock response for oversized download test."""

    status_code = 200
    headers: ClassVar[dict[str, str]] = {"content-length": str(10_000_000)}
    encoding = "utf-8"

    def raise_for_status(self):
        return None

    async def aread(self):
        return b"0" * 10_000_000


class _FakeOversizedClient:
    """Mock client that returns oversized response."""

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    async def get(self, _url, **_kwargs):
        return _FakeOversizedResponse()
