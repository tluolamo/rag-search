import asyncio
from unittest.mock import patch

from backend.query_engine import generator


def make_docs(n=5, size=200):
    base = "Lorem ipsum dolor sit amet, consectetur adipiscing elit. " * 10
    text = (base * ((size // len(base)) + 1))[:size]
    return [
        {
            "content": f"Doc {i}: " + text,
            "metadata": {"url": f"http://example.com/{i}", "chunk_index": i},
        }
        for i in range(n)
    ]


def test_generate_response_normal_path_trims_context():
    docs = make_docs(n=10, size=300)

    # Force small context window
    with patch("backend.query_engine.generator.get_max_tokens", return_value=256):
        out = asyncio.run(
            generator.generate_response(
                query="Tell me about the features and usage.",
                context_docs=docs,
                llm_model="llama3.2:3b",
                system_prompt=None,
                model_context_windows={"llama3.2:3b": 256},
                default_context_window=256,
            )
        )
    assert out["answer"]
    assert out["model"] == "llama3.2:3b"


def test_generate_response_long_query_refuses():
    docs = make_docs(n=3, size=50)

    long_q = "What? " * 1000  # extremely long

    with patch("backend.query_engine.generator.get_max_tokens", return_value=64):
        out = asyncio.run(
            generator.generate_response(
                query=long_q,
                context_docs=docs,
                llm_model="llama3.2:3b",
                system_prompt=None,
                model_context_windows={"llama3.2:3b": 64},
                default_context_window=64,
            )
        )
    assert "too long" in out["answer"].lower()
    assert out["tokens_used"] == 0


def test_generate_response_timeout_error_message():
    docs = make_docs(n=3, size=100)

    with (
        patch("backend.query_engine.generator.get_max_tokens", return_value=8192),
        patch(
            "backend.query_engine.generator.acompletion",
            side_effect=Exception("timeout"),
        ),
    ):
        out = asyncio.run(
            generator.generate_response(
                query="Explain the system.",
                context_docs=docs,
                llm_model="llama3.2:3b",
                system_prompt=None,
                model_context_windows={"llama3.2:3b": 256},
                default_context_window=256,
            )
        )
    assert out["answer"].lower().startswith("error")
    assert out["tokens_used"] == 0
