"""
Tests for db_manager functional API

Focuses on exception handling and error paths to improve coverage.
"""

import asyncio
from unittest.mock import MagicMock, patch

import pytest

from crawler_service.db_manager import (
    add_chunks,
    create_db_context,
    embed,
    get_collection_stats,
)


@pytest.fixture
def mock_dependencies():
    """Mock SentenceTransformer and ChromaDB at library level"""
    with (
        patch("crawler_service.db_manager.SentenceTransformer") as mock_st,
        patch("crawler_service.db_manager.chromadb.HttpClient") as mock_chroma,
        patch("crawler_service.db_manager.get_settings") as mock_settings,
    ):
        # Mock settings
        settings = MagicMock()
        settings.EMBEDDING_MODEL = "test-model"
        settings.CHROMA_SERVER_HOST = "localhost"
        settings.CHROMA_SERVER_HTTP_PORT = 8000
        mock_settings.return_value = settings

        # Mock embedding model
        mock_model = MagicMock()
        mock_model.encode = MagicMock(return_value=MagicMock(tolist=lambda: [0.1] * 384))
        mock_st.return_value = mock_model

        # Mock ChromaDB
        mock_collection = MagicMock()
        mock_collection.add = MagicMock()
        mock_collection.count = MagicMock(return_value=10)

        mock_chroma_instance = MagicMock()
        mock_chroma_instance.get_collection = MagicMock(return_value=mock_collection)
        mock_chroma_instance.create_collection = MagicMock(return_value=mock_collection)
        mock_chroma.return_value = mock_chroma_instance

        yield {
            "st": mock_st,
            "chroma": mock_chroma,
            "settings": mock_settings,
            "model": mock_model,
            "collection": mock_collection,
            "chroma_instance": mock_chroma_instance,
        }


def test_create_db_context(mock_dependencies):  # noqa: ARG001
    """Test creating a database context using functional API"""
    context = create_db_context(agent_id="test-agent-func")

    # Verify context has all required keys
    assert "agent_id" in context
    assert "collection_name" in context
    assert "embedding_model" in context
    assert "chroma_client" in context
    assert "collection" in context

    # Verify values
    assert context["agent_id"] == "test-agent-func"
    assert context["collection_name"] == "agent_test-agent-func"
    assert context["embedding_model"] is not None
    assert context["collection"] is not None


def test_create_db_context_missing_host():
    """Test that ChromaHostNotConfiguredError is raised when host is not set"""
    with (
        patch("crawler_service.db_manager.SentenceTransformer") as mock_st,
        patch("crawler_service.db_manager.get_settings") as mock_settings,
    ):
        # Mock settings with no CHROMA_SERVER_HOST
        settings = MagicMock()
        settings.EMBEDDING_MODEL = "test-model"
        settings.CHROMA_SERVER_HOST = None
        settings.CHROMA_SERVER_HTTP_PORT = 8000
        mock_settings.return_value = settings

        mock_model = MagicMock()
        mock_st.return_value = mock_model

        # Should raise RuntimeError
        with pytest.raises(RuntimeError, match="CHROMA_SERVER_HOST is required"):
            create_db_context(agent_id="test-agent")


def test_create_db_context_collection_creation(mock_dependencies):
    """Test that collection is created when get_collection raises exception"""
    # Make get_collection raise exception to trigger create_collection
    mock_dependencies["chroma_instance"].get_collection.side_effect = Exception("Collection not found")

    context = create_db_context(agent_id="test-agent")

    # Verify create_collection was called
    assert mock_dependencies["chroma_instance"].create_collection.called
    assert context["collection"] is not None


def test_embed(mock_dependencies):  # noqa: ARG001
    """Test embed function with context"""
    context = create_db_context(agent_id="test-agent-embed")

    embedding = embed(context, "Test text functional")

    # Should return a list of floats
    assert isinstance(embedding, list)
    assert len(embedding) == 384
    assert all(isinstance(x, float) for x in embedding)


def test_add_chunks(mock_dependencies):
    """Test add_chunks function with context"""
    context = create_db_context(agent_id="test-agent-chunks")

    chunks = [
        {"text": "Chunk 1", "metadata": {"source": "test1"}},
        {"text": "Chunk 2", "metadata": {"source": "test2"}},
        {"text": "Chunk 3", "metadata": {"source": "test3"}},
    ]

    result = asyncio.run(add_chunks(context, chunks))

    # Should have stored all 3 chunks
    assert result["total_chunks"] == 3
    assert result["stored_chunks"] == 3

    # Verify collection.add was called for each chunk
    assert mock_dependencies["collection"].add.call_count == 3


def test_add_chunks_with_failure(mock_dependencies):
    """Test add_chunks function handles failures gracefully"""
    # Make collection.add fail for some chunks
    call_count = [0]

    def add_side_effect(*_args, **_kwargs):
        call_count[0] += 1
        if call_count[0] == 2:  # Fail on second chunk
            raise Exception("Storage error")  # noqa: TRY002, TRY003

    mock_dependencies["collection"].add.side_effect = add_side_effect

    context = create_db_context(agent_id="test-agent-fail")

    chunks = [
        {"text": "Chunk 1", "metadata": {"source": "test1"}},
        {"text": "Chunk 2", "metadata": {"source": "test2"}},  # This will fail
        {"text": "Chunk 3", "metadata": {"source": "test3"}},
    ]

    result = asyncio.run(add_chunks(context, chunks))

    # Should have stored 2 out of 3 (chunk 2 failed)
    assert result["total_chunks"] == 3
    assert result["stored_chunks"] == 2


def test_add_chunks_progress_logging(mock_dependencies):
    """Test that progress is logged every 200 chunks"""
    context = create_db_context(agent_id="test-agent-progress")

    # Create 250 chunks to trigger progress logging
    chunks = [{"text": f"Chunk {i}", "metadata": {"index": i}} for i in range(250)]

    result = asyncio.run(add_chunks(context, chunks))

    # All chunks should be stored
    assert result["total_chunks"] == 250
    assert result["stored_chunks"] == 250

    # Verify add was called 250 times
    assert mock_dependencies["collection"].add.call_count == 250


def test_add_chunks_empty_list(mock_dependencies):  # noqa: ARG001
    """Test add_chunks with empty list"""
    context = create_db_context(agent_id="test-agent-empty")

    result = asyncio.run(add_chunks(context, []))

    # Should handle empty list gracefully
    assert result["total_chunks"] == 0
    assert result["stored_chunks"] == 0


def test_get_collection_stats(mock_dependencies):  # noqa: ARG001
    """Test get_collection_stats function"""
    context = create_db_context(agent_id="test-agent-stats")

    stats = get_collection_stats(context)

    # Should return stats with agent_id and count
    assert stats["agent_id"] == "test-agent-stats"
    assert stats["total_chunks"] == 10
    assert "error" not in stats


def test_get_collection_stats_with_error(mock_dependencies):
    """Test get_collection_stats function handles errors"""
    # Make collection.count raise exception
    mock_dependencies["collection"].count.side_effect = Exception("Count failed")

    context = create_db_context(agent_id="test-agent-stats-err")

    stats = get_collection_stats(context)

    # Should return error info instead of crashing
    assert stats["agent_id"] == "test-agent-stats-err"
    assert stats["total_chunks"] == 0
    assert "error" in stats
    assert "Count failed" in stats["error"]
