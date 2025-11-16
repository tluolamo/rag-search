"""
Document Retrieval Module

Handles document retrieval from vector database with various strategies:
- Multi-query expansion
- Adaptive top-k
- Neighbor augmentation

"""

import json
import math
import os
from typing import Any

import tiktoken
from litellm import acompletion
from sentence_transformers import SentenceTransformer

from backend.config import get_settings
from backend.query_engine.llm_helpers import normalize_model_name
from rag_utils import get_logger


# Custom exceptions
class EmbeddingError(RuntimeError):
    """Raised when embedding generation fails."""


class ModelConfigurationError(ValueError):
    """Raised when required model configuration is missing."""


logger = get_logger(__name__)


# Module-level cache for embedding models (keyed by model name)
_embedding_model_cache = {}


def get_embedding_model(model_name: str | None = None):
    """
    Get or initialize embedding model (cached by model name).

    Args:
        model_name: Model name to load. If None, uses default from settings.

    Returns:
        Cached SentenceTransformer instance for the given model.
    """
    if model_name is None:
        s = get_settings()
        model_name = s.DEFAULT_EMBEDDING_MODEL

    if model_name not in _embedding_model_cache:
        logger.info(f"[EmbeddingCache] Loading model: {model_name}")
        _embedding_model_cache[model_name] = SentenceTransformer(model_name)
        logger.info(f"[EmbeddingCache] ✓ Loaded: {model_name}")

    return _embedding_model_cache[model_name]


class DocumentRetriever:
    """
    Handles document retrieval with various strategies.

    Supports:
    - Basic semantic search
    - Multi-query expansion
    - Adaptive top-k based on query length
    - Neighbor augmentation for context continuity
    """

    def __init__(
        self,
        collection,
        top_k: int = 10,
        *,
        use_multiquery: bool = False,
        multiquery_rewrites: int = 2,
        multiquery_model: str | None = None,
        llm_model: str | None = None,
        include_neighbors: bool = False,
        neighbor_window: int = 1,
        embedding_model: str | None = None,
    ):
        """
        Initialize retriever.

        Args:
            collection: ChromaDB collection to query
            top_k: Default number of documents to retrieve
            use_multiquery: Enable multi-query expansion
            multiquery_rewrites: Number of query rewrites to generate
            multiquery_model: Model to use for query rewriting
            llm_model: Default LLM model name (for rewrites if multiquery_model not set)
            include_neighbors: Include neighboring chunks for context
            neighbor_window: Number of neighbors before/after to include
            embedding_model: Embedding model name to use (from agent config)
        """
        self.collection = collection
        self.top_k = top_k
        self.use_multiquery = use_multiquery
        self.multiquery_rewrites = multiquery_rewrites
        self.multiquery_model = multiquery_model
        self.llm_model = llm_model
        self.include_neighbors = include_neighbors
        self.neighbor_window = neighbor_window
        self.tokenizer = tiktoken.get_encoding("cl100k_base")

        # Store embedding model name for lazy loading (agent-specific, not global)
        self.embedding_model_name = embedding_model or get_settings().DEFAULT_EMBEDDING_MODEL
        self._embedding_model = None  # Lazy-loaded on first use

    def generate_query_embedding(self, query: str) -> list[float]:
        """Generate embedding for user query using agent's embedding model."""
        # Use cached embedding model (shared across all retrievers with same model)
        if self._embedding_model is None:
            self._embedding_model = get_embedding_model(self.embedding_model_name)

        if self._embedding_model is None:
            raise EmbeddingError("Failed to initialize embedding model")  # noqa: TRY003

        # Disable progress bar for single query embeddings (unnecessary noise)
        embedding = self._embedding_model.encode(query, convert_to_numpy=True, show_progress_bar=False)
        if embedding is None:
            raise EmbeddingError("Failed to generate embedding")  # noqa: TRY003
        return embedding.tolist()

    def _adaptive_top_k(self, query: str, base_top_k: int) -> int:
        """
        Dynamically adjust top_k based on query length and specificity.

        Heuristics:
        - Very short queries (< 6 tokens): increase to min(2x, 30)
        - Long/detailed queries (> 20 tokens): reduce to max(0.6x, 8)
        - Otherwise: keep base_top_k
        """
        try:
            tokens = self.tokenizer.encode(query)
            n = len(tokens)
        except Exception as e:
            # Fallback to whitespace tokenization if tokenizer fails
            logger.debug(f"[RETRIEVE] Tokenization failed, falling back: {e}")
            n = len(query.split())

        if n <= 6:
            return min(max(base_top_k + 5, int(base_top_k * 1.5)), 30)
        if n >= 20:
            return max(int(base_top_k * 0.6), 8)
        return base_top_k

    async def _generate_query_rewrites(self, query: str, n: int) -> list[str]:
        """Generate up to n alternative phrasings of the query using the LLM."""
        n = max(0, int(n))
        if n == 0:
            return []

        try:
            response = await self._call_llm_for_rewrites(query, n)
            return self._parse_rewrites(response.choices[0].message.content, n)
        except Exception as e:
            logger.warning(f"[RETRIEVE] Query rewrite generation failed: {e}")
            return []

    async def _call_llm_for_rewrites(self, query: str, n: int):
        """Call LLM to generate query rewrites."""
        prompt = (
            "Rewrite the following user query into concise alternative phrasings for better retrieval.\n"
            "Return exactly one rewrite per line, no numbering or extra text.\n"
            f"Original query: {query}\n\n"
            f"Number of rewrites: {n}"
        )
        model = self.multiquery_model or self.llm_model
        if model is None:
            raise ModelConfigurationError("No model specified for query rewrites")  # noqa: TRY003
        normalized_model = normalize_model_name(model)
        s = get_settings()
        os.environ["OLLAMA_API_BASE"] = s.OLLAMA_BASE_URL
        return await acompletion(
            model=normalized_model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.7,
            max_tokens=500,
            timeout=s.OLLAMA_HTTP_TIMEOUT,
        )

    def _parse_rewrites(self, text: str, n: int) -> list[str]:
        """Parse LLM response into list of rewrites."""
        rewrites = []
        seen = set()
        for line in text.splitlines():
            s = line.strip().strip("- ")
            if len(s) < 3 or s.lower() in seen:
                continue
            seen.add(s.lower())
            rewrites.append(s)
            if len(rewrites) >= n:
                break
        return rewrites

    def _results_to_docs(self, results) -> list[dict[str, Any]]:
        """Convert ChromaDB query results to structured document list."""
        docs = []
        for i in range(len(results["documents"][0])):
            distance = results["distances"][0][i]
            similarity = math.exp(-distance)

            # Keep metadata as-is (text-only mode)
            metadata = results["metadatas"][0][i].copy()

            doc = {
                "content": results["documents"][0][i],
                "metadata": metadata,
                "relevance_score": similarity,
                "raw_distance": distance,
            }
            docs.append(doc)
        return docs

    async def retrieve(
        self,
        query: str,
        top_k: int | None = None,
    ) -> list[dict[str, Any]]:
        """
        Retrieve relevant documents for a query.

        Args:
            query: Search query
            top_k: Number of documents to retrieve (overrides config)

        Returns:
            List of relevant documents with metadata and scores
        """
        if top_k is None:
            top_k = self._adaptive_top_k(query, self.top_k)

        logger.debug(f"[RETRIEVE] Query: {query[:100]}...")
        logger.debug(f"[RETRIEVE] Retrieving top-{top_k} documents...")

        # Generate query embedding for primary query
        query_embedding = self.generate_query_embedding(query)

        if self.use_multiquery and self.multiquery_rewrites > 0:
            # Multi-query expansion
            logger.info(f"[RETRIEVE] Multi-query enabled: {self.multiquery_rewrites} rewrites")
            rewrites = await self._generate_query_rewrites(query, self.multiquery_rewrites)
            expanded_queries = [query] + [r for r in rewrites if r and r != query]
            logger.info(f"[RETRIEVE] Using {len(expanded_queries)} queries after expansion")

            retrieved_docs = self._retrieve_with_multiquery(expanded_queries, top_k)

        else:
            # Regular single query
            regular_results = self.collection.query(
                query_embeddings=[query_embedding],
                n_results=top_k,
                include=["documents", "metadatas", "distances"],
            )
            logger.info(f"[RETRIEVE] Found {len(regular_results['documents'][0])} documents")
            retrieved_docs = self._results_to_docs(regular_results)

        # Optional neighbor augmentation
        if self.include_neighbors and self.neighbor_window > 0 and retrieved_docs:
            retrieved_docs = self._augment_with_neighbors(retrieved_docs, top_k)

        return retrieved_docs

    def _retrieve_with_multiquery(self, queries: list[str], top_k: int) -> list[dict[str, Any]]:
        """Retrieve documents using multiple query phrasings and merge results."""
        per_query_k = max(3, math.ceil(top_k / len(queries)))
        merged: dict[str, Any] = {}
        counts: dict[str, int] = {}

        for q in queries:
            emb = self.generate_query_embedding(q)
            res = self.collection.query(
                query_embeddings=[emb],
                n_results=per_query_k,
                include=["documents", "metadatas", "distances"],
            )
            self._merge_query_results(res, merged, counts)

        # Apply bonus for multiple occurrences
        self._apply_multiquery_bonus(merged, counts)

        # Rank and return top_k
        merged_docs = sorted(merged.values(), key=lambda d: d["relevance_score"], reverse=True)
        logger.debug(f"[RETRIEVE] Found {len(merged_docs[:top_k])} merged results")
        return merged_docs[:top_k]

    def _merge_query_results(self, res, merged: dict, counts: dict) -> None:
        """Merge results from a single query into the merged dict."""
        for i in range(len(res["documents"][0])):
            distance = res["distances"][0][i]
            similarity = math.exp(-distance)
            md = res["metadatas"][0][i].copy()
            self._deserialize_metadata(md)

            key = (md.get("url"), md.get("chunk_index"))
            prev = merged.get(key)
            if not prev or similarity > prev["relevance_score"]:
                merged[key] = {
                    "content": res["documents"][0][i],
                    "metadata": md,
                    "relevance_score": similarity,
                    "raw_distance": distance,
                }
            counts[key] = counts.get(key, 0) + 1

    def _deserialize_metadata(self, md: dict) -> None:
        """Deserialize JSON strings in metadata fields."""
        for field in ["images", "videos"]:
            if field in md and isinstance(md[field], str):
                try:
                    md[field] = json.loads(md[field])
                except (ValueError, TypeError) as e:
                    logger.debug(f"[RETRIEVE] Failed to decode {field} metadata: {e}")

    def _apply_multiquery_bonus(self, merged: dict, counts: dict) -> None:
        """Apply relevance bonus for documents found in multiple queries."""
        for key, times in counts.items():
            if times > 1 and key in merged:
                merged[key]["relevance_score"] *= 1.0 + min(0.15, 0.03 * (times - 1))

    def _augment_with_neighbors(self, docs: list[dict[str, Any]], top_k: int) -> list[dict[str, Any]]:
        """Add neighboring chunks for better context continuity."""
        logger.debug(f"[RETRIEVE] Neighbor augmentation: window=+/-{self.neighbor_window}")

        selected = {(d["metadata"].get("url"), d["metadata"].get("chunk_index")) for d in docs}
        augmented = list(docs)
        max_primary = min(len(docs), max(5, self.top_k))

        for doc in docs[:max_primary]:
            self._add_neighbors_for_doc(doc, selected, augmented)

        cap = max(self.top_k, top_k) * (1 + min(self.neighbor_window, 2))
        return augmented[:cap] if len(augmented) > cap else augmented

    def _add_neighbors_for_doc(self, doc: dict, selected: set, augmented: list) -> None:
        """Add neighbor chunks for a single document."""
        url = doc["metadata"].get("url")
        idx = doc["metadata"].get("chunk_index")
        if url is None or idx is None:
            return

        for delta in list(range(-self.neighbor_window, 0)) + list(range(1, self.neighbor_window + 1)):
            neighbor = self._fetch_neighbor(url, idx + delta)
            if neighbor:
                self._add_neighbor_to_augmented(neighbor, doc, delta, selected, augmented)

    def _fetch_neighbor(self, url: str, neighbor_idx: int) -> dict | None:
        """Fetch a neighbor chunk from the collection."""
        try:
            got = self.collection.get(
                where={"url": url, "chunk_index": neighbor_idx},
                limit=1,
                include=["documents", "metadatas"],
            )
            return got if got and got.get("documents") else None
        except Exception as e:
            logger.debug(f"[RETRIEVE] Neighbor fetch failed for {url}#{neighbor_idx}: {e}")
            return None

    def _add_neighbor_to_augmented(self, got: dict, doc: dict, delta: int, selected: set, augmented: list) -> None:
        """Add a neighbor chunk to the augmented list."""
        md = got["metadatas"][0]
        key = (md.get("url"), md.get("chunk_index"))
        if key in selected:
            return

        rel = max(0.0, doc.get("relevance_score", 0.0) * (0.95 ** abs(delta)))
        augmented.append(
            {
                "content": got["documents"][0],
                "metadata": md,
                "relevance_score": rel,
                "raw_distance": doc.get("raw_distance", 0.0) + 0.01 * abs(delta),
            }
        )
        selected.add(key)
