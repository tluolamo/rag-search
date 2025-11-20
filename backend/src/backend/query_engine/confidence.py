"""Confidence calculation and gating logic."""


def calculate_confidence(scores: list[float], llm_guard_risk: float) -> float:
    """Calculate confidence score from relevance scores and risk."""
    if len(scores) >= 3:
        if len(scores) == 3:
            weights = [0.4, 0.3, 0.3]
        else:
            remaining_weight = 0.1
            extra_docs = len(scores) - 3
            weights = [0.4, 0.3, 0.2] + [remaining_weight / extra_docs] * extra_docs
        confidence = sum(s * w for s, w in zip(scores, weights, strict=False))
    else:
        confidence = sum(scores) / len(scores) if scores else 0.0

    # Boost if top result is strong
    if scores and scores[0] > 0.3:
        confidence = min(1.0, confidence * 1.3)

    # Apply risk-adjusted confidence
    return confidence - llm_guard_risk


def should_refuse_answer(
    confidence: float,
    scores: list[float],
    min_confidence: float | None,
    min_top1: float | None,
) -> bool:
    """Check if answer should be refused based on confidence thresholds."""
    if min_top1 is not None and scores and scores[0] < float(min_top1):
        return True
    return min_confidence is not None and confidence < float(min_confidence)
