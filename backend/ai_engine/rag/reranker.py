from abc import ABC, abstractmethod
import math
import os
import re
from threading import Lock
from typing import Any

TOKEN_RE = re.compile(r"[a-z0-9_]+")
STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "by", "for", "from", "how",
    "in", "is", "it", "of", "on", "or", "that", "the", "this", "to", "was",
    "what", "when", "where", "which", "who", "why", "with",
}


def _meaningful_tokens(text: str) -> set[str]:
    tokens = set(TOKEN_RE.findall(text.lower()))
    filtered = tokens - STOPWORDS
    return filtered or tokens


class BaseReranker(ABC):
    """Abstract reranker scoring (query, candidate_text) pairs."""

    @abstractmethod
    def rerank(
        self, query: str, candidates: list[dict[str, Any]], top_k: int = 5
    ) -> list[dict[str, Any]]:
        """Return candidates sorted descending by `rerank_score`, truncated to `top_k`."""


class CrossEncoderReranker(BaseReranker):
    """Cross-Encoder reranker using ms-marco-MiniLM-L-6-v2."""

    def __init__(self, model_name: str = "cross-encoder/ms-marco-MiniLM-L-6-v2"):
        self.model_name = model_name
        self._model = None
        self._lock = Lock()

    def _get_model(self):
        if self._model is None:
            with self._lock:
                if self._model is None:
                    from sentence_transformers import CrossEncoder

                    self._model = CrossEncoder(self.model_name)
        return self._model

    def rerank(
        self, query: str, candidates: list[dict[str, Any]], top_k: int = 5
    ) -> list[dict[str, Any]]:
        if not candidates:
            return []
        model = self._get_model()
        pairs = [(query, c["text"]) for c in candidates]
        raw_scores = model.predict(pairs)
        scored = []
        for cand, raw in zip(candidates, raw_scores):
            # Sigmoid maps raw logit to (0, 1)
            prob = 1.0 / (1.0 + math.exp(-float(raw)))
            item = dict(cand)
            item["rerank_score"] = round(prob, 4)
            scored.append(item)
        scored.sort(key=lambda x: x["rerank_score"], reverse=True)
        return scored[:top_k]


class LexicalOverlapReranker(BaseReranker):
    """
    Fast deterministic reranker blending RRF hybrid score with query-term coverage.
    Used when RERANKER_PROVIDER=lexical (e.g., offline testing without HuggingFace download).
    """

    def rerank(
        self, query: str, candidates: list[dict[str, Any]], top_k: int = 5
    ) -> list[dict[str, Any]]:
        if not candidates:
            return []
        q_tokens = _meaningful_tokens(query)
        scored = []
        for cand in candidates:
            d_tokens = _meaningful_tokens(cand.get("text", ""))
            overlap = (len(q_tokens & d_tokens) / max(1, len(q_tokens))) if q_tokens else 0.0
            rrf = float(cand.get("hybrid_score", 0.0))
            dense = max(0.0, float(cand.get("dense_score", 0.0)))
            bm25 = float(cand.get("bm25_norm_score", 0.0))
            combined = 0.50 * overlap + 0.25 * dense + 0.25 * bm25 + min(0.1, rrf)
            item = dict(cand)
            item["rerank_score"] = round(min(1.0, combined), 4)
            scored.append(item)
        scored.sort(key=lambda x: x["rerank_score"], reverse=True)
        return scored[:top_k]


_RERANKER_CACHE: dict[str, BaseReranker] = {}


def get_reranker(provider_name: str | None = None) -> BaseReranker:
    mode = (provider_name or os.getenv("RERANKER_PROVIDER", "cross_encoder")).strip().lower()
    if mode not in _RERANKER_CACHE:
        if mode == "lexical":
            _RERANKER_CACHE[mode] = LexicalOverlapReranker()
        else:
            model_name = os.getenv("RERANKER_MODEL_NAME", "cross-encoder/ms-marco-MiniLM-L-6-v2")
            _RERANKER_CACHE[mode] = CrossEncoderReranker(model_name=model_name)
    return _RERANKER_CACHE[mode]
