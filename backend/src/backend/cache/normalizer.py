"""
Query normalization for improved cache hit rates.

Normalizes queries by:
- Lowercasing
- Removing common filler words
- Normalizing whitespace
- Removing trailing punctuation
- Expanding common contractions
"""

import re

# Common prefixes to strip
STRIP_PREFIXES: list[str] = [
    r"^(please|can you|could you|would you|tell me|show me|explain|help me)\s+",
    r"^(what is|what are|how do i|how can i|where is|when is)\s+",
]

# Common contractions to expand
CONTRACTIONS: dict[str, str] = {
    "don't": "do not",
    "can't": "cannot",
    "won't": "will not",
    "shouldn't": "should not",
    "wouldn't": "would not",
    "couldn't": "could not",
    "isn't": "is not",
    "aren't": "are not",
    "wasn't": "was not",
    "weren't": "were not",
    "hasn't": "has not",
    "haven't": "have not",
    "hadn't": "had not",
    "doesn't": "does not",
    "didn't": "did not",
    "i'm": "i am",
    "you're": "you are",
    "we're": "we are",
    "they're": "they are",
    "it's": "it is",
    "that's": "that is",
    "what's": "what is",
    "who's": "who is",
    "where's": "where is",
}


def normalize_query(query: str, *, aggressive: bool = False) -> str:
    """
    Normalize a query for cache key generation.

    Args:
        query: The query to normalize
        aggressive: If True, apply more aggressive normalization
                   (may reduce precision but increase cache hits)

    Returns:
        Normalized query string
    """
    if not query:
        return ""

    normalized = query

    # Step 1: Expand contractions
    for contraction, expansion in CONTRACTIONS.items():
        # Case-insensitive replacement
        pattern = re.compile(re.escape(contraction), re.IGNORECASE)
        normalized = pattern.sub(expansion, normalized)

    # Step 2: Lowercase
    normalized = normalized.lower()

    # Step 3: Strip common prefixes (politeness, question words)
    for prefix_pattern in STRIP_PREFIXES:
        normalized = re.sub(prefix_pattern, "", normalized, flags=re.IGNORECASE)

    # Step 4: Normalize whitespace
    normalized = re.sub(r"\s+", " ", normalized).strip()

    # Step 5: Remove trailing punctuation (but keep internal punctuation)
    normalized = normalized.rstrip("?.!,;:")

    # Step 6: Aggressive mode - remove all punctuation
    if aggressive:
        normalized = re.sub(r"[^\w\s]", "", normalized)
        normalized = re.sub(r"\s+", " ", normalized).strip()

    return normalized


def get_query_variations(query: str) -> list[str]:
    """
    Generate common variations of a query for cache lookup.

    This helps find cached results even when query phrasing differs slightly.

    Args:
        query: The query to generate variations for

    Returns:
        List of query variations, ordered by specificity (most specific first)
    """
    variations = []

    # Original (case-normalized only)
    variations.append(query.lower().strip())

    # Standard normalization
    standard = normalize_query(query, aggressive=False)
    if standard and standard not in variations:
        variations.append(standard)

    # Aggressive normalization
    aggressive = normalize_query(query, aggressive=True)
    if aggressive and aggressive not in variations:
        variations.append(aggressive)

    return variations
