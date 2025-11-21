"""
Semantic similarity cache using ChromaDB.

Stores query-response pairs as embeddings, allowing retrieval of cached
responses for semantically similar queries (even with different wording).

Example:
    "What is the API key?" and "How do I get my API key?" would match
    due to high semantic similarity, returning the same cached response.
"""

import hashlib
from typing import Any

from chromadb import Collection
from sentence_transformers import SentenceTransformer

from backend.query_engine.retriever import get_embedding_model
from rag_utils import get_logger

logger = get_logger(__name__)


class SemanticCache:
    """
    Semantic similarity cache using vector search.

    Uses ChromaDB to store query embeddings and their corresponding responses.
    Retrieves cached responses when a similar query is found (cosine similarity > threshold).
    """

    def __init__(
        self,
        collection: Collection,
        embedding_model: str | None = None,
        similarity_threshold: float = 0.90,
    ):
        """
        Initialize semantic cache.

        Args:
            collection: ChromaDB collection for storing query-response pairs
            embedding_model: Embedding model name (uses shared cache)
            similarity_threshold: Minimum similarity to consider a cache hit (0-1)
        """
        self.collection = collection
        self.similarity_threshold = similarity_threshold

        # Use shared embedding model cache (same as retriever)
        self._embedding_model: SentenceTransformer | None = None
        self._embedding_model_name = embedding_model

    def _get_embedding_model(self) -> SentenceTransformer:
        """Get or load embedding model (lazy, cached)."""
        if self._embedding_model is None:
            self._embedding_model = get_embedding_model(self._embedding_model_name)
        return self._embedding_model

    def _embed_query(self, query: str) -> list[float]:
        """Generate embedding for a query."""
        model = self._get_embedding_model()
        embedding = model.encode(query, convert_to_numpy=True, show_progress_bar=False)
        return embedding.tolist()

    def _check_similarity_threshold(self, distance: float) -> tuple[bool, float]:
        """Check if similarity meets threshold. Returns (meets_threshold, similarity)."""
        # ChromaDB returns L2 distance, convert to cosine similarity
        # For normalized vectors: cosine_sim = 1 - (l2_distance^2 / 2)
        similarity = 1 - (distance**2 / 2)

        if similarity < self.similarity_threshold:
            logger.debug(f"[SemanticCache] Similarity {similarity:.3f} below threshold {self.similarity_threshold}")
            return False, similarity
        return True, similarity

    def _extract_cached_response(self, metadata: dict, similarity: float, query: str) -> str | None:
        """Extract cached response from metadata."""
        cached_response = metadata.get("response")
        if cached_response:
            logger.info(f"[SemanticCache] Hit! Similarity: {similarity:.3f} for query: {query[:50]}...")
        return cached_response

    def get(self, agent_id: str, query: str) -> str | None:
        """
        Get cached response for a semantically similar query.

        Args:
            agent_id: Agent ID for namespace isolation
            query: User query

        Returns:
            Cached response if similar query found, None otherwise
        """
        try:
            # Generate query embedding
            query_embedding = self._embed_query(query)

            # Search for similar queries
            results = self.collection.query(  # type: ignore[arg-type]
                query_embeddings=[query_embedding],  # type: ignore[arg-type]
                n_results=1,
                where={"agent_id": agent_id},
                include=["documents", "metadatas", "distances"],
            )

            if not results["ids"] or not results["ids"][0]:
                return None

            # Check similarity threshold
            distance = results["distances"][0][0]  # type: ignore[index]
            meets_threshold, similarity = self._check_similarity_threshold(distance)
            if not meets_threshold:
                return None

            # Extract cached response
            metadata = results["metadatas"][0][0]  # type: ignore[index]
            return self._extract_cached_response(metadata, similarity, query)  # type: ignore[arg-type]

        except Exception as e:
            logger.warning(f"[SemanticCache] Error during lookup: {e}")
            return None

    def set(
        self,
        agent_id: str,
        query: str,
        response: str,
        conversation_id: str | None = None,
        metadata: dict[str, Any] | None = None,
    ) -> bool:
        """
        Cache a query-response pair.

        Args:
            agent_id: Agent ID for namespace isolation
            query: User query
            response: LLM response to cache
            conversation_id: Optional conversation ID
            metadata: Optional additional metadata

        Returns:
            True if successful, False otherwise
        """
        try:
            # Generate embedding
            query_embedding = self._embed_query(query)

            # Create document ID (hash of query + agent_id)
            doc_id = hashlib.sha256(f"{agent_id}:{query}".encode()).hexdigest()[:16]

            # Prepare metadata
            meta = metadata or {}
            meta.update(
                {
                    "agent_id": agent_id,
                    "response": response,
                    "query": query[:500],  # Store truncated query for debugging
                }
            )
            if conversation_id:
                meta["conversation_id"] = conversation_id

            # Store in collection
            # Note: Using query as document (for metadata search)
            # The embedding is what matters for similarity search
            self.collection.upsert(  # type: ignore[arg-type]
                ids=[doc_id],
                embeddings=[query_embedding],  # type: ignore[arg-type]
                documents=[query],  # Store query as document
                metadatas=[meta],
            )

            logger.debug(f"[SemanticCache] Stored query: {query[:50]}...")
        except Exception as e:
            logger.warning(f"[SemanticCache] Error during storage: {e}")
            return False
        else:
            return True

    def invalidate_agent(self, agent_id: str) -> int:
        """
        Invalidate all cached queries for an agent.

        Args:
            agent_id: Agent ID

        Returns:
            Number of entries deleted
        """
        try:
            # Get all entries for this agent
            results = self.collection.get(where={"agent_id": agent_id})

            if not results["ids"]:
                return 0

            # Delete all matching IDs
            self.collection.delete(ids=results["ids"])

            count = len(results["ids"])
            logger.info(f"[SemanticCache] Invalidated {count} entries for agent {agent_id}")
        except Exception as e:
            logger.warning(f"[SemanticCache] Error during invalidation: {e}")
            return 0
        else:
            return count

    def clear(self) -> bool:
        """
        Clear all cached entries.

        Returns:
            True if successful, False otherwise
        """
        try:
            # Get all IDs
            results = self.collection.get()

            if results["ids"]:
                self.collection.delete(ids=results["ids"])

            logger.info("[SemanticCache] Cleared all entries")
        except Exception as e:
            logger.warning(f"[SemanticCache] Error during clear: {e}")
            return False
        else:
            return True


def get_semantic_cache(
    collection: Collection,
    embedding_model: str | None = None,
    similarity_threshold: float = 0.90,
) -> SemanticCache:
    """
    Create a semantic cache instance.

    Args:
        collection: ChromaDB collection for cache storage
        embedding_model: Embedding model name
        similarity_threshold: Minimum similarity for cache hits

    Returns:
        SemanticCache instance
    """
    return SemanticCache(
        collection=collection,
        embedding_model=embedding_model,
        similarity_threshold=similarity_threshold,
    )
