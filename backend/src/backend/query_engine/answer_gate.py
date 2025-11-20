"""LLM-based answer gating logic."""

import os
from typing import Any

from litellm import acompletion

from backend.config import get_settings
from rag_utils import get_logger

from .llm_helpers import normalize_model_name

logger = get_logger(__name__)


async def check_can_answer(
    query: str,
    context_docs: list[dict[str, Any]],
    gate_model: str,
) -> bool:
    """Check if LLM can answer based on context.

    Returns:
        True if can answer, False if should refuse
    """
    try:
        small_ctx = "\n\n".join(d["content"] for d in context_docs[:3])
        gate_prompt = (
            "Based only on the following Context, can the Question be answered with high confidence?\n"
            "Answer strictly with YES or NO.\n\n"
            f"Context:\n{small_ctx}\n\n"
            f"Question: {query}\n\n"
            "Answer:"
        )

        normalized_gate_model = normalize_model_name(gate_model)
        s = get_settings()
        os.environ["OLLAMA_API_BASE"] = s.OLLAMA_BASE_URL

        gate_resp = await acompletion(
            model=normalized_gate_model,
            messages=[{"role": "user", "content": gate_prompt}],
            temperature=0,
            max_tokens=10,
            timeout=10.0,
        )

        raw = gate_resp.choices[0].message.content.strip()
        logger.debug(f"[GATE] can_answer response: {raw}")

        return raw.upper().startswith("Y")
    except Exception:
        return True
