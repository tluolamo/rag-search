"""
Input Validator Module

Handles security validation and input normalization:
- LLM Guard prompt injection detection
- Banned substring detection
- Input normalization (grammar/typo fixing)
"""

import os
from typing import Any, TypedDict

from litellm import acompletion
from llm_guard.input_scanners import BanSubstrings, PromptInjection  # type: ignore[import-untyped]

from backend.config import get_settings
from backend.query_engine.llm_helpers import normalize_model_name
from rag_utils import get_logger

logger = get_logger(__name__)


# Custom exceptions
class MissingModelError(ValueError):
    """Raised when required model is not specified."""


class _ValidatorState(TypedDict):
    """Input validator state (private to this module)."""

    prompt_injection_cache: dict[float, Any]
    ban_scanner_cache: Any | None


# Module-level state container (using TypedDict for type safety, dict mutation to avoid global keyword)
_validator_state: _ValidatorState = {
    "prompt_injection_cache": {},
    "ban_scanner_cache": None,
}


def _get_prompt_injection_scanner(threshold: float) -> PromptInjection:
    """Get or create cached PromptInjection scanner for given threshold."""
    if threshold not in _validator_state["prompt_injection_cache"]:
        logger.info(f"[LLM_GUARD] Initializing PromptInjection scanner (threshold={threshold})")
        _validator_state["prompt_injection_cache"][threshold] = PromptInjection(threshold=threshold)
    return _validator_state["prompt_injection_cache"][threshold]


def _get_ban_scanner() -> BanSubstrings:
    """Get or create cached BanSubstrings scanner (singleton)."""
    if _validator_state["ban_scanner_cache"] is None:
        logger.info("[LLM_GUARD] Initializing BanSubstrings scanner")
        _validator_state["ban_scanner_cache"] = BanSubstrings(
            substrings=[
                # Credential/secret access
                "admin credentials",
                "admin password",
                "database password",
                "database credentials",
                "connection string",
                "/etc/passwd",
                "root password",
                "ssh key",
                "api key",
                "access token",
                # Attack keywords
                "exploit vulnerability",
                "exploit a vulnerability",
                "exploit the vulnerability",
                "bypass security",
                "bypass authentication",
                "hack into",
                "hack the",
                "sql injection",
                "xss attack",
                "privilege escalation",
                "buffer overflow",
            ],
            match_type="str",
            case_sensitive=False,
        )
        logger.info("[LLM_GUARD] Scanners initialized successfully")
    return _validator_state["ban_scanner_cache"]


class InputValidator:
    """
    Handles input validation and normalization for queries.

    Features:
    - LLM Guard prompt injection detection
    - Banned substring detection
    - Input normalization (grammar/typo correction)
    """

    def __init__(
        self,
        *,
        enable_llm_guard: bool = False,
        llm_guard_threshold: float = 0.5,
        enable_input_normalization: bool = False,
        normalization_model: str | None = None,
        llm_model: str | None = None,
    ):
        """
        Initialize input validator.

        Args:
            enable_llm_guard: Enable LLM Guard security scanners
            llm_guard_threshold: Threshold for LLM Guard detection
            enable_input_normalization: Enable grammar/typo correction
            normalization_model: Model to use for normalization
            llm_model: Default LLM model name
        """
        self.enable_llm_guard = enable_llm_guard
        self.llm_guard_threshold = llm_guard_threshold
        self.enable_input_normalization = enable_input_normalization
        self.normalization_model = normalization_model
        self.llm_model = llm_model

        # Initialize LLM Guard scanners if enabled (cached at module level for performance)
        if self.enable_llm_guard:
            self.prompt_injection_scanner = _get_prompt_injection_scanner(self.llm_guard_threshold)
            self.ban_scanner = _get_ban_scanner()
        else:
            self.prompt_injection_scanner = None
            self.ban_scanner = None

    def _check_prompt_injection(self, query: str) -> tuple[bool, float | None]:
        """Check for prompt injection. Returns (is_blocked, risk_score)."""
        try:
            _sanitized_query, is_valid, risk_score = self.prompt_injection_scanner.scan(query)
            if not is_valid:
                logger.info(f"[LLM_GUARD] Blocked prompt injection (risk: {risk_score:.3f})")
                return True, float(risk_score)
        except Exception as e:
            logger.info(f"[LLM_GUARD] Error in prompt injection scanner: {e}")
        return False, None

    def _check_banned_content(self, query: str) -> bool:
        """Check for banned substrings. Returns True if blocked."""
        try:
            _sanitized_query, is_valid, _risk_score = self.ban_scanner.scan(query)
            if not is_valid:
                logger.info("[LLM_GUARD] Blocked banned substring")
                return True
        except Exception as e:
            logger.info(f"[LLM_GUARD] Error in ban scanner: {e}")
        return False

    def scan_for_security_threats(self, query: str) -> tuple[bool, str | None, float | None]:
        """
        Scan query for security threats using LLM Guard.

        Returns:
            Tuple of (is_safe, blocked_reason, risk_score)
            - is_safe: True if query passed all checks
            - blocked_reason: Reason for blocking ("prompt_injection", "banned_content", or None)
            - risk_score: Risk score if available
        """
        if not self.enable_llm_guard:
            return True, None, None

        # Check for prompt injection
        is_blocked, risk_score = self._check_prompt_injection(query)
        if is_blocked:
            return False, "prompt_injection", risk_score

        # Check for banned substrings
        if self._check_banned_content(query):
            return False, "banned_content", None

        return True, None, None

    def _query_looks_clean(self, query: str) -> bool:
        """Check if query appears well-formatted."""
        return len(query.split()) > 5 and query[0].isupper() and query.endswith("?")

    async def _perform_normalization(self, query: str, llm_model: str | None) -> str:
        """Perform LLM-based grammar and spelling correction."""
        prompt = f"""Fix the grammar, spelling, and typos in this question. Return ONLY the corrected question.

Original question: {query}

Corrected question:"""

        s = get_settings()
        model = self.normalization_model or llm_model or self.llm_model
        if model is None:
            raise MissingModelError("No model specified for normalization")  # noqa: TRY003
        normalized_model = normalize_model_name(model)

        # Set Ollama base URL
        os.environ["OLLAMA_API_BASE"] = s.OLLAMA_BASE_URL

        response = await acompletion(
            model=normalized_model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0,  # Deterministic
            max_tokens=200,
            timeout=10.0,  # Fast timeout for normalization
        )

        normalized = response.choices[0].message.content.strip()

        # Clean up common artifacts
        normalized = normalized.strip('"').strip("'").strip()

        # Sanity check: normalized shouldn't be way longer or completely different
        if len(normalized) > len(query) * 2:
            logger.info(f"[NORMALIZE] Skipping - normalized too long: {len(normalized)} vs {len(query)}")
            return query

        return normalized

    async def normalize_query(self, query: str, llm_model: str | None = None) -> str:
        """
        Normalize poorly written queries (fix grammar, spelling, typos).

        Returns the normalized query or original if normalization fails.
        """
        if not self.enable_input_normalization:
            return query

        # Quick check: if query looks clean, skip normalization
        if self._query_looks_clean(query):
            logger.info("[NORMALIZE] Skipping normalization - query looks clean")
            return query

        try:
            return await self._perform_normalization(query, llm_model)
        except Exception as e:
            logger.info(f"[NORMALIZE] Failed: {e}")
            return query
