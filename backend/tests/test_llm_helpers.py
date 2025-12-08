"""
Unit tests for LLM helper functions.

Tests the normalize_model_name function to ensure proper provider prefix handling.
"""

from backend.query_engine.llm_helpers import normalize_model_name


class TestNormalizeModelName:
    """Test cases for normalize_model_name function."""

    def test_model_already_has_provider_prefix(self):
        """Models with existing provider prefixes should be returned unchanged."""
        assert normalize_model_name("ollama/llama3.2:3b") == "ollama/llama3.2:3b"
        assert normalize_model_name("anthropic/claude-3") == "anthropic/claude-3"
        assert normalize_model_name("openai/gpt-4") == "openai/gpt-4"
        assert normalize_model_name("custom/model") == "custom/model"

    def test_openai_models_no_prefix_needed(self):
        """OpenAI models should be returned without adding a prefix."""
        assert normalize_model_name("gpt-4") == "gpt-4"
        assert normalize_model_name("gpt-4-turbo") == "gpt-4-turbo"
        assert normalize_model_name("gpt-3.5-turbo") == "gpt-3.5-turbo"
        assert normalize_model_name("o1-preview") == "o1-preview"
        assert normalize_model_name("o1-mini") == "o1-mini"
        assert normalize_model_name("text-embedding-ada-002") == "text-embedding-ada-002"
        assert normalize_model_name("text-davinci-003") == "text-davinci-003"

    def test_anthropic_models_no_prefix_needed(self):
        """Anthropic models should be returned without adding a prefix."""
        assert normalize_model_name("claude-3-5-sonnet-20241022") == "claude-3-5-sonnet-20241022"
        assert normalize_model_name("claude-3-opus") == "claude-3-opus"
        assert normalize_model_name("claude-2") == "claude-2"

    def test_ollama_models_get_prefix(self):
        """Models without provider prefix should get ollama/ prefix."""
        assert normalize_model_name("llama3.2:3b") == "ollama/llama3.2:3b"
        assert normalize_model_name("mistral") == "ollama/mistral"
        assert normalize_model_name("phi3") == "ollama/phi3"
        assert normalize_model_name("codellama:13b") == "ollama/codellama:13b"

    def test_edge_cases(self):
        """Test edge cases and unusual model names."""
        # Model name that starts with similar characters but isn't OpenAI/Anthropic
        assert normalize_model_name("custom-gpt") == "ollama/custom-gpt"
        assert normalize_model_name("my-claude-model") == "ollama/my-claude-model"

        # Single character model name
        assert normalize_model_name("x") == "ollama/x"

        # Model with special characters
        assert normalize_model_name("model:latest") == "ollama/model:latest"
        assert normalize_model_name("model_v2") == "ollama/model_v2"
