"""
Conversation History Manager Module

Handles conversation history management:
- History size management and compression
- Summarization of long conversations
- Query rephrasing with context
"""

import os

import tiktoken
from litellm import acompletion

from backend.config import get_settings
from backend.query_engine.llm_helpers import normalize_model_name
from rag_utils import get_logger

logger = get_logger(__name__)


class ConversationHistoryManager:
    """
    Manages conversation history for multi-turn conversations.

    Features:
    - History size management (token-based)
    - Automatic summarization of older messages
    - Query rephrasing with conversation context
    """

    def __init__(
        self,
        llm_model: str,
        *,
        enable_conversation_history: bool = True,
        max_history_token_ratio: float = 0.3,
        history_summarization_threshold: float = 0.8,
        model_context_windows: dict[str, int] | None = None,
        default_context_window: int = 8192,
    ):
        """
        Initialize conversation history manager.

        Args:
            llm_model: LLM model name
            enable_conversation_history: Whether to use conversation history
            max_history_token_ratio: Max ratio of context window for history
            history_summarization_threshold: When to trigger summarization
            model_context_windows: Mapping of model names to context windows
            default_context_window: Default context window
        """
        self.llm_model = llm_model
        self.enable_conversation_history = enable_conversation_history
        self.max_history_token_ratio = max_history_token_ratio
        self.history_summarization_threshold = history_summarization_threshold
        self.model_context_windows = model_context_windows or {}
        self.default_context_window = default_context_window
        self.tokenizer = tiktoken.get_encoding("cl100k_base")

    def _count_tokens(self, text: str) -> int:
        """Count tokens in text using the tokenizer."""
        return len(self.tokenizer.encode(text))

    def _get_history_tokens(self, conversation_history: list[dict[str, str]]) -> int:
        """Get total token count of conversation history."""
        if not conversation_history:
            return 0
        history_text = "\n".join(f"{msg['role']}: {msg['content']}" for msg in conversation_history)
        return self._count_tokens(history_text)

    async def _summarize_history(self, history: list[dict[str, str]], llm_model: str | None = None) -> str:
        """Summarize conversation history to save tokens."""
        if not history:
            return ""

        # Format history for summarization
        history_text = "\n".join(f"{msg['role'].capitalize()}: {msg['content']}" for msg in history)

        prompt = f"""Summarize the following conversation concisely, preserving key information and context:

{history_text}

Summary:"""

        try:
            s = get_settings()
            model = llm_model or self.llm_model
            normalized_model = normalize_model_name(model)

            # Set Ollama base URL
            os.environ["OLLAMA_API_BASE"] = s.OLLAMA_BASE_URL

            response = await acompletion(
                model=normalized_model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0,
                max_tokens=500,
                timeout=30.0,
            )

            summary = response.choices[0].message.content.strip()
            logger.info(f"[HISTORY] Summarized {len(history)} messages into {self._count_tokens(summary)} tokens")
        except Exception as e:
            logger.info(f"[HISTORY] Summarization error: {e}, keeping original")
            return history_text
        else:
            return summary

    async def manage_history(
        self,
        conversation_history: list[dict[str, str]],
        llm_model: str | None = None,
    ) -> list[dict[str, str]]:
        """
        Manage conversation history size.

        - If history exceeds threshold, summarize older half while keeping recent half intact
        - Returns potentially compressed history (stateless - doesn't modify input)
        """
        if not self.enable_conversation_history or not conversation_history:
            return conversation_history

        # Calculate max allowed history tokens
        context_window = self.model_context_windows.get(llm_model or self.llm_model, self.default_context_window)
        max_history_tokens = int(context_window * self.max_history_token_ratio)
        summarize_threshold = int(max_history_tokens * self.history_summarization_threshold)

        current_history_tokens = self._get_history_tokens(conversation_history)

        # If history exceeds threshold, summarize older half
        if current_history_tokens > summarize_threshold:
            logger.info(
                f"[HISTORY] History tokens ({current_history_tokens}) exceeds threshold ({summarize_threshold})"
            )

            # Split history: older half to summarize, newer half to keep
            split_point = len(conversation_history) // 2
            older_history = conversation_history[:split_point]
            newer_history = conversation_history[split_point:]

            # Summarize older half
            summary = await self._summarize_history(older_history, llm_model)

            # Return compressed history with summary + newer messages
            compressed_history = [
                {
                    "role": "system",
                    "content": f"Previous conversation summary: {summary}",
                },
                *newer_history,
            ]

            new_token_count = self._get_history_tokens(compressed_history)
            logger.info(f"[HISTORY] Compressed {current_history_tokens} → {new_token_count} tokens")
            return compressed_history

        return conversation_history

    def _select_history_for_rephrasing(self, conversation_history: list[dict[str, str]]) -> list[dict[str, str]]:
        """Select relevant history messages for rephrasing."""
        # Check if first message is a summary
        has_summary = conversation_history and conversation_history[0].get("role") == "system"

        if has_summary and len(conversation_history) > 5:
            # Use summary + last 4 messages (2 Q&A pairs)
            summary_msg = conversation_history[0]
            recent_messages = conversation_history[-4:]
            return [summary_msg, *recent_messages]

        # Use all history (already limited by checkpoint or it's a short conversation)
        return conversation_history

    def _format_history_for_prompt(self, history: list[dict[str, str]]) -> str:
        """Format conversation history for the rephrasing prompt."""
        return "\n".join(
            f"{msg['role'].capitalize()}: {msg['content'][:500]}"  # Limit each message to 500 chars
            for msg in history
        )

    def _validate_rephrased_query(self, rephrased: str, original_query: str) -> str:
        """Validate and clean rephrased query. Returns original if invalid."""
        # Clean up common artifacts
        rephrased = rephrased.strip('"').strip("'").strip()

        # Sanity check: rephrased shouldn't be way longer
        if len(rephrased) > len(original_query) * 3:
            logger.info(f"[REPHRASE] Skipping - rephrased too long: {len(rephrased)} vs {len(original_query)}")
            return original_query

        if rephrased and rephrased != original_query:
            logger.info(f"[REPHRASE] Original: {original_query}")
            logger.info(f"[REPHRASE] Rephrased: {rephrased}")
            return rephrased

        return original_query

    async def rephrase_with_context(
        self,
        query: str,
        conversation_history: list[dict[str, str]],
        llm_model: str | None = None,
    ) -> str:
        """
        Rephrase user question using conversation context to make it self-contained.

        Examples:
        - History: "What can the product do?" → Answer about features
        - Question: "Can you tell me more about the first one?"
        - Rephrased: "Can you tell me more about Real-time Insights in the product?"

        This enables better RAG retrieval by converting context-dependent questions
        into standalone queries.
        """
        if not conversation_history:
            return query

        # Select and format history
        history_to_use = self._select_history_for_rephrasing(conversation_history)
        history_text = self._format_history_for_prompt(history_to_use)

        prompt = f"""Given the conversation history below, rephrase the question to be self-contained.

Replace pronouns (it, that, this, the first one, etc.) with the actual entities they refer to.
Make the question standalone so someone reading it without context would understand what's being asked.

If the question is already self-contained, return it unchanged.
Return ONLY the rephrased question, nothing else.

Conversation history:
{history_text}

Current question: {query}

Rephrased question:"""

        try:
            s = get_settings()
            model = llm_model or self.llm_model
            normalized_model = normalize_model_name(model)

            os.environ["OLLAMA_API_BASE"] = s.OLLAMA_BASE_URL

            response = await acompletion(
                model=normalized_model,
                messages=[{"role": "user", "content": prompt}],
                temperature=0,  # Deterministic
                max_tokens=300,
                timeout=10.0,  # Fast timeout
            )

            rephrased = response.choices[0].message.content.strip()
            return self._validate_rephrased_query(rephrased, query)
        except Exception as e:
            logger.info(f"[REPHRASE] Failed: {e}")
            return query
