"""
LLM Helper Functions

Shared utilities for working with LLM models across the query engine.
"""


def normalize_model_name(model: str) -> str:
    """
    Normalize model name for LiteLLM.

    LiteLLM requires provider prefixes for non-OpenAI models:
    - ollama models: "ollama/llama3.2:3b"
    - OpenAI models: "gpt-4" (no prefix)
    - Anthropic models: "claude-3-5-sonnet-20241022" (no prefix)

    Args:
        model: Model name (with or without provider prefix)

    Returns:
        Normalized model name with appropriate provider prefix
    """
    if "/" in model:
        return model

    openai_prefixes = ["gpt-", "o1-", "text-"]
    anthropic_prefixes = ["claude-"]

    if any(model.startswith(prefix) for prefix in openai_prefixes + anthropic_prefixes):
        return model

    return f"ollama/{model}"
