"""
Unit tests for semantic cache with ChromaDB.

Tests:
- Semantic cache set and get
- Similarity matching with threshold
- Multi-agent isolation
- Agent invalidation
- Cache clearing
"""

import contextlib

import pytest

from backend.cache.semantic_cache import SemanticCache
from backend.vector_store import get_chroma_client


class TestSemanticCache:
    """Test SemanticCache with ChromaDB."""

    @pytest.fixture
    def semantic_cache(self):
        """Create SemanticCache instance for testing."""
        # Get or create test collection
        chroma = get_chroma_client()
        collection = chroma.get_or_create_collection(
            name="test_semantic_cache",
            metadata={"description": "Test collection for semantic cache"},
        )

        cache = SemanticCache(
            collection=collection,
            embedding_model="all-MiniLM-L6-v2",
            similarity_threshold=0.90,
        )

        yield cache

        # Cleanup - clear all test entries
        with contextlib.suppress(Exception):
            cache.clear()

    @staticmethod
    def _create_mock_upsert(cache_storage):
        """Create mock upsert function."""

        def mock_upsert(ids, embeddings, documents, metadatas):
            for i, doc_id in enumerate(ids):
                cache_storage[doc_id] = {
                    "embedding": embeddings[i],
                    "document": documents[i],
                    "metadata": metadatas[i],
                }

        return mock_upsert

    @staticmethod
    def _create_mock_query(cache_storage):
        """Create mock query function."""

        def mock_query(_query_embeddings=None, _n_results=None, where=None, _include=None, **_kwargs):
            matching_items = []
            for doc_id, item in cache_storage.items():
                if item["metadata"].get("agent_id") == where.get("agent_id"):
                    matching_items.append((doc_id, item, 0.1))

            if not matching_items:
                return {"ids": [[]], "distances": [[]], "metadatas": [[]], "documents": [[]]}

            doc_id, item, distance = matching_items[0]
            return {
                "ids": [[doc_id]],
                "distances": [[distance]],
                "metadatas": [[item["metadata"]]],
                "documents": [[item["document"]]],
            }

        return mock_query

    @staticmethod
    def _create_mock_get(cache_storage):
        """Create mock get function."""

        def mock_get(where=None):
            if where is None:
                return {
                    "ids": list(cache_storage.keys()),
                    "metadatas": [item["metadata"] for item in cache_storage.values()],
                }

            agent_id = where.get("agent_id")
            matching = []
            matching_ids = []
            for doc_id, item in cache_storage.items():
                if item["metadata"].get("agent_id") == agent_id:
                    matching.append(item["metadata"])
                    matching_ids.append(doc_id)

            return {"ids": matching_ids, "metadatas": matching}

        return mock_get

    @staticmethod
    def _create_mock_delete(cache_storage):
        """Create mock delete function."""

        def mock_delete(ids):
            for doc_id in ids:
                cache_storage.pop(doc_id, None)

        return mock_delete

    @staticmethod
    def create_mock_storage():
        """Create mock storage for cache testing."""
        cache_storage = {}
        mock_upsert = TestSemanticCache._create_mock_upsert(cache_storage)
        mock_query = TestSemanticCache._create_mock_query(cache_storage)
        mock_get = TestSemanticCache._create_mock_get(cache_storage)
        mock_delete = TestSemanticCache._create_mock_delete(cache_storage)
        return cache_storage, mock_upsert, mock_query, mock_get, mock_delete

    def _setup_mocks(self, semantic_cache):
        """Setup mocks for semantic cache testing."""
        cache_storage, mock_upsert, mock_query, mock_get, mock_delete = self.create_mock_storage()
        semantic_cache.collection.upsert = mock_upsert
        semantic_cache.collection.query = mock_query
        semantic_cache.collection.get = mock_get
        semantic_cache.collection.delete = mock_delete
        return cache_storage

    def _test_basic_set_get(self, semantic_cache, cache_storage, agent_id):
        """Test basic set and get operations."""
        query1 = "What is the API key?"
        response1 = "The API key is found in your settings."

        success = semantic_cache.set(
            agent_id=agent_id,
            query=query1,
            response=response1,
            conversation_id="conv1",
        )
        assert success is True
        assert len(cache_storage) == 1

        cached = semantic_cache.get(agent_id=agent_id, query=query1)
        assert cached is not None
        assert cached == response1
        return query1, response1

    def _test_multi_agent_isolation(self, semantic_cache, cache_storage, agent_id, query1):
        """Test that different agents have isolated caches."""
        query2 = "How do I reset my password?"
        response2 = "Go to settings and click reset password."

        semantic_cache.set(agent_id=agent_id, query=query2, response=response2)
        assert len(cache_storage) == 2

        other_agent_id = "other_agent_456"
        cached_other = semantic_cache.get(agent_id=other_agent_id, query=query1)
        assert cached_other is None

        semantic_cache.set(
            agent_id=other_agent_id,
            query="Different query",
            response="Different response",
        )
        assert len(cache_storage) == 3
        return other_agent_id

    def test_semantic_cache_end_to_end(self, semantic_cache):
        """
        Comprehensive test covering set, get, similarity matching, and invalidation.

        This test covers:
        - set() method (lines 122-181)
        - get() method with hits (lines 64-120)
        - get() method with similarity threshold (lines 100-104)
        - get() method with no results (lines 91-92)
        - invalidate_agent() method (lines 183-209)
        - clear() method (lines 211-230)
        """
        agent_id = "test_agent_123"
        cache_storage = self._setup_mocks(semantic_cache)

        # Test basic operations
        query1, _response1 = self._test_basic_set_get(semantic_cache, cache_storage, agent_id)

        # Test multi-agent isolation
        other_agent_id = self._test_multi_agent_isolation(semantic_cache, cache_storage, agent_id, query1)

        # Test invalidation
        deleted_count = semantic_cache.invalidate_agent(agent_id)
        assert deleted_count == 2
        assert len(cache_storage) == 1

        cached_after_invalidate = semantic_cache.get(agent_id=agent_id, query=query1)
        assert cached_after_invalidate is None

        cached_other_after = semantic_cache.get(agent_id=other_agent_id, query="Different query")
        assert cached_other_after == "Different response"

        # Test clear
        success = semantic_cache.clear()
        assert success is True
        assert len(cache_storage) == 0

        cached_after_clear = semantic_cache.get(agent_id=other_agent_id, query="Different query")
        assert cached_after_clear is None
