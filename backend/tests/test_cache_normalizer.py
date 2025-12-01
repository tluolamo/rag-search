"""
Unit tests for query normalization and cache key generation.

Tests:
- Query normalization (lowercase, whitespace, punctuation)
- Contraction expansion
- Prefix stripping
- Aggressive mode normalization
- Cache key generation
"""

from backend.cache import (
    get_cache_key,
    get_query_variations,
    normalize_query,
)


class TestQueryNormalizer:
    """Test query normalization for cache hits."""

    def test_basic_normalization(self):
        """Test basic query normalization."""
        # Lowercase
        assert normalize_query("HELLO WORLD") == "hello world"

        # Whitespace normalization
        assert normalize_query("hello   world") == "hello world"
        assert normalize_query("  hello world  ") == "hello world"

        # Trailing punctuation
        assert normalize_query("hello world?") == "hello world"
        assert normalize_query("hello world!?") == "hello world"

    def test_contraction_expansion(self):
        """Test contraction expansion."""
        assert normalize_query("don't") == "do not"
        assert normalize_query("can't") == "cannot"
        assert normalize_query("what's") == "what is"
        assert normalize_query("I'm") == "i am"

    def test_prefix_stripping(self):
        """Test common prefix stripping."""
        # "please" is stripped, but "tell me" remains
        assert normalize_query("please tell me about X") == "tell me about x"
        assert normalize_query("can you explain X") == "explain x"
        # "what is" is stripped as a unit
        assert normalize_query("what is X") == "x"
        # "how do i" is stripped as a unit
        assert normalize_query("how do I do X") == "do x"

    def test_aggressive_mode(self):
        """Test aggressive normalization."""
        # Removes all punctuation (including "what's" -> "what is" then strips "what is")
        result = normalize_query("what's the price of X-12?", aggressive=True)
        # "what's" expands to "what is", then "what is" prefix is stripped
        assert result == "the price of x12"

    def test_get_variations(self):
        """Test query variation generation."""
        variations = get_query_variations("Please tell me: what's the API?")

        # Should have 3 variations: original (case-normalized), standard, aggressive
        assert len(variations) >= 2
        assert len(variations) <= 3

        # All should be different (unless normalization has no effect)
        # First is case-normalized only
        assert variations[0] == "please tell me: what's the api?"


class TestCacheKeyGeneration:
    """Test cache key generation."""

    def test_basic_key_generation(self):
        """Test basic cache key format."""
        key = get_cache_key(prefix="llm", agent_id="agent123", query="hello world")

        # Format: prefix:agent_id:hash
        parts = key.split(":")
        assert len(parts) == 3
        assert parts[0] == "llm"
        assert parts[1] == "agent123"
        assert len(parts[2]) == 16  # SHA256 truncated to 16 chars

    def test_normalized_query_preferred(self):
        """Test that normalized query is used if provided."""
        key1 = get_cache_key(
            prefix="llm",
            agent_id="agent123",
            query="HELLO WORLD",
            normalized_query="hello world",
        )
        key2 = get_cache_key(
            prefix="llm",
            agent_id="agent123",
            query="different",
            normalized_query="hello world",
        )

        # Should be the same since normalized_query is the same
        assert key1 == key2

    def test_conversation_context(self):
        """Test conversation ID inclusion."""
        key1 = get_cache_key(prefix="llm", agent_id="agent123", query="hello", conversation_id="conv1")
        key2 = get_cache_key(prefix="llm", agent_id="agent123", query="hello", conversation_id="conv2")

        # Different conversation IDs should produce different keys
        assert key1 != key2

    def test_deterministic_keys(self):
        """Test that keys are deterministic."""
        key1 = get_cache_key(prefix="llm", agent_id="agent123", query="hello world")
        key2 = get_cache_key(prefix="llm", agent_id="agent123", query="hello world")

        assert key1 == key2
