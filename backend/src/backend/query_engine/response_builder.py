"""Response building utilities."""

from typing import Any


def create_refusal_response(
    confidence: float,
    processing_time: int,
    llm_model: str,
) -> dict[str, Any]:
    """Create a refusal response dict."""
    return {
        "answer": "I can only help with questions related to my knowledge domain.",
        "confidence": round(confidence, 2),
        "processing_time_ms": processing_time,
        "tokens_used": 0,
        "model": llm_model,
    }


def create_no_context_response(
    processing_time: int,
    llm_model: str,
) -> dict[str, Any]:
    """Create response when no context is found."""
    return {
        "answer": "I couldn't find any relevant information to answer your question.",
        "confidence": 0.0,
        "processing_time_ms": processing_time,
        "tokens_used": 0,
        "model": llm_model,
    }


def create_cached_response(
    cached_answer: str,
    processing_time: int,
    llm_model: str,
) -> dict[str, Any]:
    """Create response from cache."""
    return {
        "answer": cached_answer,
        "confidence": 1.0,
        "processing_time_ms": processing_time,
        "tokens_used": 0,
        "model": llm_model,
        "cached": True,
    }


def create_blocked_response(
    processing_time: int,
    llm_model: str,
    blocked_reason: str,
    risk_score: float | None = None,
) -> dict[str, Any]:
    """Create response for blocked queries."""
    result = {
        "answer": "I can only help with questions related to my knowledge domain.",
        "confidence": 0.0,
        "processing_time_ms": processing_time,
        "tokens_used": 0,
        "model": llm_model,
        "blocked_reason": blocked_reason,
    }
    if risk_score is not None:
        result["risk_score"] = float(risk_score)
    return result


def finalize_response(
    answer: str,
    confidence: float,
    processing_time: int,
    tokens_used: int,
    model: str,
) -> dict[str, Any]:
    """Create final response dict."""
    return {
        "answer": answer,
        "confidence": round(confidence, 2),
        "processing_time_ms": processing_time,
        "tokens_used": tokens_used,
        "model": model,
    }
