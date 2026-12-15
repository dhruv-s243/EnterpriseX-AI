from abc import ABC, abstractmethod
from dataclasses import dataclass
import logging
import os

logger = logging.getLogger(__name__)


@dataclass
class LLMResponse:
    content: str
    provider: str
    model: str
    is_fallback: bool = False


def classify_intent_rules(query: str) -> str:
    """Deterministic intent classification for reliable enterprise routing."""
    q = query.lower()
    if any(k in q for k in ("production loss", "downtime", "yesterday", "oee", "efficiency", "scrap")):
        return "PRODUCTION_LOSS_ANALYSIS"
    if any(k in q for k in ("sop", "manual", "policy", "procedure", "document", "how to", "torque", "spec")) and not any(
        k in q for k in ("work order", "prepare", "create", "draft", "breakdown")
    ):
        return "KNOWLEDGE_QA"
    if any(k in q for k in ("work order", "maintenance", "breakdown", "repair", "machine", "equipment")):
        return "MAINTENANCE_ADVISORY"
    if any(k in q for k in ("inventory", "stock", "reorder", "purchase", "vendor", "procurement", "po ", "pr ")):
        return "INVENTORY_CHECK"
    if any(k in q for k in ("sop", "manual", "policy", "procedure", "document", "how to", "torque", "spec")):
        return "KNOWLEDGE_QA"
    return "GENERAL_COPILOT"


class BaseLLMClient(ABC):
    """Abstract interface for LLM chat completion providers."""

    provider_name: str
    model_name: str

    @abstractmethod
    def generate(
        self, *, system_prompt: str, user_prompt: str, temperature: float = 0.1
    ) -> LLMResponse:
        """Generate a text response from system and user prompts."""

    def classify_intent(self, query: str) -> dict[str, str]:
        intent = classify_intent_rules(query)
        return {
            "intent": intent,
            "provider": self.provider_name,
            "model": self.model_name,
        }


class OpenAILLMClient(BaseLLMClient):
    """OpenAI API chat model adapter via LangChain."""

    def __init__(self, api_key: str | None = None, model_name: str | None = None):
        self.api_key = api_key or os.getenv("OPENAI_API_KEY", "")
        self.model_name = model_name or os.getenv("OPENAI_MODEL", "gpt-4o-mini")
        self.provider_name = "openai"

    def generate(
        self, *, system_prompt: str, user_prompt: str, temperature: float = 0.1
    ) -> LLMResponse:
        if not self.api_key:
            raise RuntimeError("OPENAI_API_KEY is not configured.")
        from langchain_core.messages import HumanMessage, SystemMessage
        from langchain_openai import ChatOpenAI

        llm = ChatOpenAI(
            api_key=self.api_key,
            model=self.model_name,
            temperature=temperature,
            timeout=30,
        )
        msg = llm.invoke(
            [SystemMessage(content=system_prompt), HumanMessage(content=user_prompt)]
        )
        return LLMResponse(
            content=str(msg.content),
            provider=self.provider_name,
            model=self.model_name,
            is_fallback=False,
        )


class OllamaLLMClient(BaseLLMClient):
    """Local Ollama LLM adapter optimized for laptop VRAM/RAM."""

    def __init__(self, base_url: str | None = None, model_name: str | None = None):
        self.base_url = base_url or os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
        self.model_name = model_name or os.getenv("OLLAMA_MODEL", "llama3.2:3b")
        self.provider_name = "ollama"

    def generate(
        self, *, system_prompt: str, user_prompt: str, temperature: float = 0.1
    ) -> LLMResponse:
        from langchain_core.messages import HumanMessage, SystemMessage
        from langchain_ollama import ChatOllama

        llm = ChatOllama(
            base_url=self.base_url,
            model=self.model_name,
            temperature=temperature,
            num_ctx=4096,
        )
        msg = llm.invoke(
            [SystemMessage(content=system_prompt), HumanMessage(content=user_prompt)]
        )
        return LLMResponse(
            content=str(msg.content),
            provider=self.provider_name,
            model=self.model_name,
            is_fallback=False,
        )


class DeterministicFallbackLLMClient(BaseLLMClient):
    """
    Zero-external-dependency local fallback synthesizer.
    Never invents facts: strictly echoes verified structured data passed in the user prompt.
    """

    def __init__(self):
        self.provider_name = "deterministic_local"
        self.model_name = "rule-grounded-synthesizer-v1"

    def generate(
        self, *, system_prompt: str, user_prompt: str, temperature: float = 0.0
    ) -> LLMResponse:
        return LLMResponse(
            content=user_prompt.strip(),
            provider=self.provider_name,
            model=self.model_name,
            is_fallback=True,
        )


class ResilientLLMClient(BaseLLMClient):
    """Wraps a primary LLM client with safe fallback when local Ollama/OpenAI is unavailable."""

    def __init__(self, primary: BaseLLMClient, allow_fallback: bool = True):
        self.primary = primary
        self.fallback = DeterministicFallbackLLMClient()
        self.allow_fallback = allow_fallback
        self.provider_name = primary.provider_name
        self.model_name = primary.model_name

    def generate(
        self, *, system_prompt: str, user_prompt: str, temperature: float = 0.1
    ) -> LLMResponse:
        try:
            return self.primary.generate(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=temperature,
            )
        except Exception as exc:
            if not self.allow_fallback:
                raise
            logger.warning(
                "Primary LLM provider '%s' unavailable (%s); using deterministic local fallback.",
                self.primary.provider_name,
                exc,
            )
            return self.fallback.generate(
                system_prompt=system_prompt,
                user_prompt=user_prompt,
                temperature=0.0,
            )


def get_llm_client(provider: str | None = None) -> BaseLLMClient:
    """Factory returning the configured LLM client (ollama, openai, or deterministic)."""
    mode = (provider or os.getenv("LLM_PROVIDER", "ollama")).strip().lower()
    allow_fallback = os.getenv("LLM_ALLOW_FALLBACK", "true").strip().lower() in {
        "1",
        "true",
        "yes",
    }

    if mode == "deterministic":
        return DeterministicFallbackLLMClient()
    if mode == "openai":
        return ResilientLLMClient(OpenAILLMClient(), allow_fallback=allow_fallback)
    return ResilientLLMClient(OllamaLLMClient(), allow_fallback=allow_fallback)
