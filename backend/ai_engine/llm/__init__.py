"""LLM integration layer supporting Ollama (local), OpenAI, and deterministic fallback."""

from .provider import (
    BaseLLMClient,
    DeterministicFallbackLLMClient,
    LLMResponse,
    OllamaLLMClient,
    OpenAILLMClient,
    ResilientLLMClient,
    classify_intent_rules,
    get_llm_client,
)

__all__ = [
    "BaseLLMClient",
    "DeterministicFallbackLLMClient",
    "LLMResponse",
    "OllamaLLMClient",
    "OpenAILLMClient",
    "ResilientLLMClient",
    "classify_intent_rules",
    "get_llm_client",
]
