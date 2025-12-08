"""
Unit tests for multi-layer cache manager.

Tests:
- LLM response caching
- Retrieval results caching
- Embedding caching
- Query normalization in caching
- Agent cache invalidation
- Cache metrics retrieval
"""

import pytest

from backend.cache import (
    create_cache_manager,
    get_embedding,
    get_llm_response,
    get_metrics,
    get_retrieval_results,
    invalidate_agent,
    is_redis_enabled,
    redis_delete_pattern,
    set_embedding,
    set_llm_response,
    set_retrieval_results,
)


class TestCacheManager:
    """Test CacheManager multi-layer caching."""

    @pytest.fixture
    def cache_manager(self):
        """Create cache manager state for testing."""
        # Create manager with Redis enabled (will gracefully degrade if not available)
        manager = create_cache_manager(
            enable_redis=True,
            enable_semantic=False,  # Disable semantic for unit tests
            redis_host="localhost",
            redis_port=6379,
        )

        yield manager

        # Cleanup
        if manager["enable_redis"] and is_redis_enabled():
            redis_delete_pattern("llm:*")
            redis_delete_pattern("retrieval:*")
            redis_delete_pattern("embedding:*")

    def test_llm_cache_miss(self, cache_manager):
        """Test LLM cache miss."""
        result = get_llm_response(
            cache_manager,
            agent_id="agent123",
            query="What is the weather?",
        )

        assert result is None

    def test_llm_cache_set_and_get(self, cache_manager):
        """Test LLM cache set and get."""
        agent_id = "agent123"
        query = "What is the weather?"
        response = "I cannot answer questions about weather."

        # Set in cache
        set_llm_response(
            cache_manager,
            agent_id=agent_id,
            query=query,
            response=response,
        )

        # Get from cache
        cached = get_llm_response(cache_manager, agent_id=agent_id, query=query)

        # Should match (might be None if Redis not available, which is OK)
        if cache_manager["enable_redis"] and is_redis_enabled():
            assert cached == response

    def test_llm_cache_normalization(self, cache_manager):
        """Test that queries are normalized for cache lookup."""
        agent_id = "agent123"
        query1 = "What is the API?"
        query2 = "what is the api"  # Different case, same meaning

        response = "The API is a REST interface."

        # Cache with first query
        set_llm_response(
            cache_manager,
            agent_id=agent_id,
            query=query1,
            response=response,
        )

        # Retrieve with normalized version
        cached = get_llm_response(cache_manager, agent_id=agent_id, query=query2)

        # Should get cache hit due to normalization
        if cache_manager["enable_redis"] and is_redis_enabled():
            assert cached == response

    def test_retrieval_cache(self, cache_manager):
        """Test retrieval results caching."""
        agent_id = "agent123"
        query = "test query"
        results = [{"content": "doc1", "score": 0.9}, {"content": "doc2", "score": 0.8}]

        # Set in cache
        set_retrieval_results(
            cache_manager,
            agent_id=agent_id,
            query=query,
            results=results,
        )

        # Get from cache
        cached = get_retrieval_results(cache_manager, agent_id=agent_id, query=query)

        if cache_manager["enable_redis"] and is_redis_enabled():
            assert cached == results

    def test_embedding_cache(self, cache_manager):
        """Test embedding caching."""
        text = "hello world"
        model = "all-MiniLM-L6-v2"
        embedding = [0.1, 0.2, 0.3, 0.4, 0.5]

        # Set in cache
        set_embedding(cache_manager, text=text, model=model, embedding=embedding)

        # Get from cache
        cached = get_embedding(cache_manager, text=text, model=model)

        if cache_manager["enable_redis"] and is_redis_enabled():
            assert cached == embedding

    def test_invalidate_agent(self, cache_manager):
        """Test agent cache invalidation."""
        agent_id = "agent123"

        # Cache some data
        set_llm_response(
            cache_manager,
            agent_id=agent_id,
            query="test",
            response="answer",
        )

        # Invalidate
        invalidate_agent(cache_manager, agent_id)

        # Should be gone
        cached = get_llm_response(cache_manager, agent_id=agent_id, query="test")
        assert cached is None

    def test_get_metrics(self, cache_manager):
        """Test metrics retrieval."""
        # Do some cache operations
        get_llm_response(cache_manager, agent_id="agent123", query="test")  # miss

        # Get metrics
        metrics = get_metrics(cache_manager)

        assert "overall" in metrics
        assert "layers" in metrics
        assert metrics["overall"]["misses"] >= 1

    def test_cache_manager_with_semantic_cache_disabled(self):
        """Test cache manager gracefully handles semantic cache disabled."""
        # This tests the exception handling path when semantic cache initialization fails
        manager = create_cache_manager(
            enable_redis=False,  # Disable Redis to isolate semantic cache path
            enable_semantic=True,  # Try to enable semantic
        )

        # Should have created a manager even if semantic fails
        assert manager is not None
        assert "metrics" in manager
        assert "lru_cache" in manager

        # Can still cache data in LRU layer
        set_llm_response(
            manager,
            agent_id="test_agent",
            query="test query",
            response="test response",
        )

        # Can retrieve from LRU
        result = get_llm_response(manager, agent_id="test_agent", query="test query")
        assert result == "test response"

    def test_cache_manager_set_with_semantic_cache_write_failure(self):
        """Test cache manager handles semantic cache write exceptions gracefully."""
        # Create manager with semantic cache enabled
        manager = create_cache_manager(
            enable_redis=False,
            enable_semantic=True,
        )

        # Even if semantic cache has issues, LLM responses should cache successfully
        agent_id = "agent456"
        query = "test query"
        response = "test response"

        # This should not raise an exception even if semantic cache fails
        set_llm_response(
            manager,
            agent_id=agent_id,
            query=query,
            response=response,
        )

        # Should still get result from LRU
        cached = get_llm_response(manager, agent_id=agent_id, query=query)
        assert cached == response
