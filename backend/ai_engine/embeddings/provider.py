from abc import ABC, abstractmethod
import hashlib
import math
import os
import re
from threading import Lock

TOKEN_RE = re.compile(r"[a-z0-9_]+")


class BaseEmbeddingProvider(ABC):
    """Abstract interface for dense text embeddings."""

    dimension: int

    @abstractmethod
    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        """Generate L2-normalized embedding vectors for a list of document chunks."""

    @abstractmethod
    def embed_query(self, text: str) -> list[float]:
        """Generate an L2-normalized embedding vector for a query string."""


class SentenceTransformerProvider(BaseEmbeddingProvider):
    """Local Sentence Transformers embedding provider optimized for laptop CPU/GPU."""

    def __init__(self, model_name: str = "sentence-transformers/all-MiniLM-L6-v2"):
        self.model_name = model_name
        self.dimension = 384
        self._model = None
        self._lock = Lock()

    def _get_model(self):
        if self._model is None:
            with self._lock:
                if self._model is None:
                    from sentence_transformers import SentenceTransformer

                    self._model = SentenceTransformer(self.model_name)
                    dim = self._model.get_sentence_embedding_dimension()
                    if dim:
                        self.dimension = int(dim)
        return self._model

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        if not texts:
            return []
        model = self._get_model()
        vectors = model.encode(texts, normalize_embeddings=True, show_progress_bar=False)
        return [vec.tolist() for vec in vectors]

    def embed_query(self, text: str) -> list[float]:
        model = self._get_model()
        vec = model.encode([text], normalize_embeddings=True, show_progress_bar=False)[0]
        return vec.tolist()


class HashingEmbeddingProvider(BaseEmbeddingProvider):
    """
    Deterministic zero-download feature-hashing dense embedding provider.
    Useful in air-gapped environments or fast unit tests without HuggingFace Hub access.
    """

    def __init__(self, dimension: int = 384):
        self.dimension = dimension

    def _embed_single(self, text: str) -> list[float]:
        vec = [0.0] * self.dimension
        tokens = TOKEN_RE.findall(text.lower())
        if not tokens:
            return vec
        # Unigrams + bigrams for better semantic overlap
        features = list(tokens) + [
            f"{tokens[i]}_{tokens[i + 1]}" for i in range(len(tokens) - 1)
        ]
        for feat in features:
            digest = hashlib.blake2b(feat.encode("utf-8"), digest_size=8).digest()
            idx = int.from_bytes(digest[:4], "little") % self.dimension
            sign = 1.0 if (digest[4] & 1) == 0 else -1.0
            vec[idx] += sign
        norm = math.sqrt(sum(v * v for v in vec))
        if norm > 0:
            vec = [v / norm for v in vec]
        return vec

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [self._embed_single(t) for t in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._embed_single(text)


_PROVIDER_CACHE: dict[str, BaseEmbeddingProvider] = {}


def get_embedding_provider(provider_name: str | None = None) -> BaseEmbeddingProvider:
    """Return a cached embedding provider configured by env or argument."""
    mode = (provider_name or os.getenv("EMBEDDING_PROVIDER", "sentence_transformers")).strip().lower()
    if mode not in _PROVIDER_CACHE:
        if mode == "hashing":
            _PROVIDER_CACHE[mode] = HashingEmbeddingProvider(dimension=384)
        else:
            model_name = os.getenv("EMBEDDING_MODEL_NAME", "sentence-transformers/all-MiniLM-L6-v2")
            _PROVIDER_CACHE[mode] = SentenceTransformerProvider(model_name=model_name)
    return _PROVIDER_CACHE[mode]
