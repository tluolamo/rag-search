"""Query Engine - Orchestrates RAG pipeline."""

import sys
import time
from pathlib import Path
from typing import Any, TypedDict

import httpx

from backend.cache import create_cache_manager, get_llm_response, set_llm_response
from backend.config import get_settings
from backend.vector_store import get_chroma_client
from rag_utils import get_logger

from . import generator
from .answer_gate import check_can_answer
from .confidence import calculate_confidence, should_refuse_answer
from .history_manager import ConversationHistoryManager
from .input_validator import InputValidator
from .response_builder import (
    create_blocked_response,
    create_cached_response,
    create_no_context_response,
    create_refusal_response,
    finalize_response,
)
from .retriever import DocumentRetriever

logger = get_logger(__name__)


class CollectionNotFoundError(ValueError):
    """Raised when a vector store collection is not found."""

    def __init__(self, collection_name: str, error: Exception):
        super().__init__(
            f"Collection '{collection_name}' not found. Load data first via the API or frontend. Error: {error}"
        )


_parent = str(Path(__file__).parent.parent)
if _parent not in sys.path:
    sys.path.insert(0, _parent)


class _EngineState(TypedDict):
    """Query engine state."""

    chroma_client: Any | None
    http_client: Any | None


_engine_state: _EngineState = {"chroma_client": None, "http_client": None}


def get_chroma():
    """Get or initialize Chroma client (lazy)"""
    if _engine_state["chroma_client"] is None:
        _engine_state["chroma_client"] = get_chroma_client()
    return _engine_state["chroma_client"]


def get_http_client():
    """Get or initialize HTTP client (lazy)."""
    if _engine_state["http_client"] is None:
        s = get_settings()
        _engine_state["http_client"] = httpx.AsyncClient(timeout=s.OLLAMA_HTTP_TIMEOUT)
    return _engine_state["http_client"]


class QueryEngine:
    """Query engine for RAG system."""

    def __init__(self, agent_id: str, config: dict[str, Any] | None = None, *, bypass_cache: bool = False):
        """Initialize query engine for an agent."""
        self.agent_id = agent_id
        self.collection_name = f"agent_{agent_id}"
        self.config = config or {}
        self.bypass_cache = bypass_cache

        s = get_settings()
        self.llm_model = self.config.get("llm_model", s.DEFAULT_LLM_MODEL)
        self.embedding_model = self.config.get("embedding_model", s.DEFAULT_EMBEDDING_MODEL)
        self.top_k = self.config.get("top_k", s.DEFAULT_TOP_K)

        self._cache_manager = None
        if not self.bypass_cache and s.ENABLE_CACHE:
            self._cache_manager = self._init_cache_manager(s)

        self._load_feature_flags(s)

        try:
            self.collection = get_chroma().get_collection(name=self.collection_name)
        except Exception as e:
            raise CollectionNotFoundError(self.collection_name, e) from e

        self._init_components(s)

    def _init_cache_manager(self, settings):
        """Initialize cache manager if enabled."""
        try:
            return create_cache_manager(
                enable_redis=settings.ENABLE_REDIS_CACHE,
                enable_semantic=settings.ENABLE_SEMANTIC_CACHE,
                redis_host=settings.REDIS_HOST,
                redis_port=settings.REDIS_PORT,
            )
        except Exception as e:
            logger.warning(f"[QueryEngine] Failed to initialize cache: {e}")
            return None

    def _load_feature_flags(self, settings):
        """Load feature flags from config."""
        self.use_multiquery = bool(self.config.get("use_multiquery", settings.USE_MULTIQUERY))
        self.multiquery_rewrites = int(self.config.get("multiquery_rewrites", settings.MULTIQUERY_REWRITES))
        self.multiquery_model = self.config.get("multiquery_model", None)
        self.include_neighbors = bool(self.config.get("include_neighbors", False))
        self.neighbor_window = int(self.config.get("neighbor_window", 1))
        self.min_confidence_to_answer = self.config.get("min_confidence_to_answer", settings.MIN_CONFIDENCE_TO_ANSWER)
        self.min_top1_to_answer = self.config.get("min_top1_to_answer", settings.MIN_TOP1_TO_ANSWER)
        self.enable_can_answer_check = bool(self.config.get("can_answer_check", settings.CAN_ANSWER_CHECK))
        self.can_answer_model = self.config.get("can_answer_model", settings.CAN_ANSWER_MODEL)
        self.system_prompt = self.config.get("system_prompt", None)

    def _init_components(self, settings):
        """Initialize modular components."""
        self.retriever = DocumentRetriever(
            collection=self.collection,
            top_k=self.top_k,
            use_multiquery=self.use_multiquery,
            multiquery_rewrites=self.multiquery_rewrites,
            multiquery_model=self.multiquery_model,
            llm_model=self.llm_model,
            include_neighbors=self.include_neighbors,
            neighbor_window=self.neighbor_window,
            embedding_model=self.embedding_model,
        )

        self.generator_config = {
            "llm_model": self.llm_model,
            "system_prompt": self.system_prompt,
            "model_context_windows": settings.MODEL_CONTEXT_WINDOWS,
            "default_context_window": settings.default_context_window,
        }

        self.history_manager = ConversationHistoryManager(
            llm_model=self.llm_model,
            enable_conversation_history=bool(
                self.config.get("enable_conversation_history", settings.ENABLE_CONVERSATION_HISTORY)
            ),
            max_history_token_ratio=float(self.config.get("max_history_token_ratio", settings.MAX_HISTORY_TOKEN_RATIO)),
            history_summarization_threshold=float(
                self.config.get("history_summarization_threshold", settings.HISTORY_SUMMARIZATION_THRESHOLD)
            ),
            model_context_windows=settings.MODEL_CONTEXT_WINDOWS,
            default_context_window=settings.default_context_window,
        )

        self.validator = InputValidator(
            enable_llm_guard=bool(self.config.get("enable_llm_guard", settings.ENABLE_LLM_GUARD)),
            llm_guard_threshold=float(self.config.get("llm_guard_threshold", settings.LLM_GUARD_THRESHOLD)),
            enable_input_normalization=bool(self.config.get("enable_input_normalization", False)),
            normalization_model=self.config.get("normalization_model", None),
            llm_model=self.llm_model,
        )

    async def retrieve(self, query: str, top_k: int | None = None) -> list[dict[str, Any]]:
        """Retrieve relevant documents for a query."""
        return await self.retriever.retrieve(query=query, top_k=top_k)

    async def generate_response(
        self, query: str, context_docs: list[dict[str, Any]], llm_model: str | None = None
    ) -> dict[str, Any]:
        """Generate response using LLM."""
        return await generator.generate_response(
            query=query,
            context_docs=context_docs,
            llm_model=llm_model or self.generator_config["llm_model"],
            system_prompt=self.generator_config["system_prompt"],
            model_context_windows=self.generator_config["model_context_windows"],
            default_context_window=self.generator_config["default_context_window"],
        )

    async def _check_cache(self, query: str, llm_model: str | None, start_time: float) -> dict[str, Any] | None:
        """Check cache for existing response."""
        if self._cache_manager is None:
            return None
        cached_response = get_llm_response(
            self._cache_manager, agent_id=self.agent_id, query=query, conversation_id=None
        )
        if cached_response is not None:
            processing_time = int((time.perf_counter() - start_time) * 1000)
            logger.info(f"[CACHE] Hit! Returning cached response (took {processing_time}ms)")
            return create_cached_response(cached_response, processing_time, llm_model or self.llm_model)
        return None

    def _check_security(
        self, query: str, start_time: float, llm_model: str | None
    ) -> tuple[dict[str, Any] | None, float]:
        """Check security threats and return (blocked_response, risk_score)."""
        is_safe, blocked_reason, risk_score = self.validator.scan_for_security_threats(query)

        if not is_safe and blocked_reason == "banned_content":
            processing_time = int((time.perf_counter() - start_time) * 1000)
            logger.info(f"[LLM_GUARD] Hard blocked: {blocked_reason}")
            return (
                create_blocked_response(processing_time, llm_model or self.llm_model, blocked_reason, risk_score),
                0.0,
            )

        if not is_safe and blocked_reason == "prompt_injection":
            logger.info(
                f"[LLM_GUARD] Prompt injection risk detected: {risk_score:.3f} (will adjust confidence after retrieval)"
            )

        return None, float(risk_score) if risk_score is not None else 0.0

    async def _normalize_query_if_enabled(self, query: str, llm_model: str | None) -> str:
        """Normalize query if enabled."""
        if not self.validator.enable_input_normalization:
            return query
        try:
            normalized_query = await self.validator.normalize_query(query, llm_model)
            if normalized_query and normalized_query != query:
                logger.info(f"[NORMALIZE] Original: {query}")
                logger.info(f"[NORMALIZE] Cleaned:  {normalized_query}")
                return normalized_query
        except Exception as e:
            logger.info(f"[NORMALIZE] Error in normalization: {e}")
        return query

    async def _rephrase_with_history_if_enabled(
        self, query: str, conversation_history: list[dict[str, str]] | None, llm_model: str | None
    ) -> str:
        """Rephrase query with conversation history if enabled."""
        if not (self.history_manager.enable_conversation_history and conversation_history):
            return query
        try:
            rephrased = await self.history_manager.rephrase_with_context(query, conversation_history, llm_model)
            if rephrased != query:
                return rephrased
        except Exception as e:
            logger.info(f"[REPHRASE] Error in rephrasing: {e}")
        return query

    async def _prepare_query(
        self, query: str, conversation_history: list[dict[str, str]] | None, llm_model: str | None
    ) -> str:
        """Normalize and rephrase query with conversation context."""
        query = await self._normalize_query_if_enabled(query, llm_model)
        return await self._rephrase_with_history_if_enabled(query, conversation_history, llm_model)

    async def _check_can_answer_gate(
        self,
        query: str,
        context_docs: list[dict[str, Any]],
        confidence: float,
        start_time: float,
        llm_model: str | None,
    ) -> dict[str, Any] | None:
        """Check if LLM can answer based on context."""
        if not self.enable_can_answer_check:
            return None
        gate_model = self.can_answer_model or llm_model or self.llm_model
        can_answer = await check_can_answer(query, context_docs, gate_model)
        if not can_answer:
            processing_time = int((time.perf_counter() - start_time) * 1000)
            return create_refusal_response(confidence, processing_time, gate_model)
        return None

    def _store_in_cache(self, query: str, answer: str, confidence: float) -> None:
        """Store response in cache if conditions are met."""
        if self._cache_manager is not None and confidence >= 0.5:
            try:
                set_llm_response(
                    self._cache_manager, agent_id=self.agent_id, query=query, response=answer, conversation_id=None
                )
                logger.debug(f"[CACHE] Stored response for query: {query[:50]}...")
            except Exception as e:
                logger.warning(f"[CACHE] Failed to store response: {e}")

    async def _retrieve_and_validate_context(
        self, retrieval_query: str, top_k: int | None, start_time: float, llm_guard_risk: float
    ) -> tuple[list[dict[str, Any]], float] | dict[str, Any]:
        """Retrieve documents and validate we have sufficient context."""
        t0 = time.perf_counter()
        context_docs = await self.retrieve(retrieval_query, top_k=top_k)
        t1 = time.perf_counter()
        logger.debug(f"[TIMING] Retrieval: {1000 * (t1 - t0):.1f} ms")

        if not context_docs:
            total_time = int((time.perf_counter() - start_time) * 1000)
            logger.debug(f"[TIMING] Total: {total_time} ms (no context found)")
            return create_no_context_response(total_time, self.llm_model)

        scores = [doc["relevance_score"] for doc in context_docs]
        confidence = calculate_confidence(scores, llm_guard_risk)
        logger.debug(f"[CHAT] Adjusted confidence: {confidence:.3f}, LLM Guard risk: {llm_guard_risk:.3f}")
        return context_docs, confidence

    async def _generate_and_finalize_response(
        self,
        retrieval_query: str,
        context_docs: list[dict[str, Any]],
        llm_model: str | None,
        confidence: float,
        start_time: float,
        original_query: str,
    ) -> dict[str, Any]:
        """Generate LLM response and finalize with metadata."""
        t2 = time.perf_counter()
        result = await self.generate_response(retrieval_query, context_docs, llm_model=llm_model)
        t3 = time.perf_counter()
        logger.debug(f"[TIMING] LLM/generation: {1000 * (t3 - t2):.1f} ms")

        processing_time = int((time.perf_counter() - start_time) * 1000)
        logger.debug(f"[TIMING] Total: {processing_time} ms\n")

        final = finalize_response(result["answer"], confidence, processing_time, result["tokens_used"], result["model"])
        self._store_in_cache(original_query, result["answer"], confidence)
        return final

    async def _perform_initial_checks(
        self, query: str, start_time: float, llm_model: str | None, conversation_history: list[dict[str, str]] | None
    ) -> tuple[str, float, dict[str, Any] | None]:
        """Perform cache, security checks and query preparation."""
        cached = await self._check_cache(query, llm_model, start_time)
        if cached:
            return "", 0.0, cached

        if self.history_manager.enable_conversation_history and conversation_history:
            conversation_history = await self.history_manager.manage_history(conversation_history, llm_model)

        blocked, llm_guard_risk = self._check_security(query, start_time, llm_model)
        if blocked:
            return "", llm_guard_risk, blocked

        retrieval_query = await self._prepare_query(query, conversation_history, llm_model)
        return retrieval_query, llm_guard_risk, None

    async def chat(
        self,
        query: str,
        top_k: int | None = None,
        llm_model: str | None = None,
        conversation_history: list[dict[str, str]] | None = None,
    ) -> dict[str, Any]:
        """Complete query pipeline: retrieve + generate with optional conversation history."""
        start_time = time.perf_counter()
        logger.info(f"\n[CHAT] Query: {query}")

        retrieval_query, llm_guard_risk, early_exit = await self._perform_initial_checks(
            query, start_time, llm_model, conversation_history
        )
        if early_exit:
            return early_exit

        result = await self._retrieve_and_validate_context(retrieval_query, top_k, start_time, llm_guard_risk)
        if isinstance(result, dict):
            return result
        context_docs, confidence = result

        scores = [doc["relevance_score"] for doc in context_docs]
        if should_refuse_answer(confidence, scores, self.min_confidence_to_answer, self.min_top1_to_answer):
            processing_time = int((time.perf_counter() - start_time) * 1000)
            return create_refusal_response(confidence, processing_time, llm_model or self.llm_model)

        gate_result = await self._check_can_answer_gate(query, context_docs, confidence, start_time, llm_model)
        if gate_result:
            return gate_result

        return await self._generate_and_finalize_response(
            retrieval_query, context_docs, llm_model, confidence, start_time, query
        )
