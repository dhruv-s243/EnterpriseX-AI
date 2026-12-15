import re
from typing import Any

from rank_bm25 import BM25Okapi

from ai_engine.embeddings import BaseEmbeddingProvider, get_embedding_provider

from .reranker import STOPWORDS, BaseReranker, get_reranker
from .vector_store import QdrantVectorStore

TOKEN_RE = re.compile(r"[a-z0-9_]+")


class RAGPipeline:
    """
    Hybrid Retrieval-Augmented Generation pipeline:
    Dense Qdrant vector search + BM25 lexical retrieval + RRF fusion + Reranking
    + Prompt-injection safe context assembly + Citation & insufficient-evidence checks.
    """

    def __init__(
        self,
        *,
        embedder: BaseEmbeddingProvider | None = None,
        vector_store: QdrantVectorStore | None = None,
        reranker: BaseReranker | None = None,
    ):
        self.embedder = embedder or get_embedding_provider()
        self.vector_store = vector_store or QdrantVectorStore(vector_size=self.embedder.dimension)
        self.reranker = reranker or get_reranker()

    def _bm25_search(
        self,
        query: str,
        corpus_chunks: list[dict[str, Any]],
        top_k: int = 20,
    ) -> list[dict[str, Any]]:
        if not corpus_chunks:
            return []
        tokenized_corpus = [TOKEN_RE.findall(c.get("text", "").lower()) for c in corpus_chunks]
        raw_q_tokens = TOKEN_RE.findall(query.lower())
        query_tokens = [t for t in raw_q_tokens if t not in STOPWORDS] or raw_q_tokens
        if not query_tokens or not any(tokenized_corpus):
            return []

        bm25 = BM25Okapi(tokenized_corpus)
        scores = bm25.get_scores(query_tokens)
        max_score = max(scores) if len(scores) > 0 else 0.0

        # BM25Okapi can produce <= 0 scores on tiny corpora (N <= 2) when terms appear in all docs;
        # fall back to normalized query-term overlap so lexical matching remains valid.
        if max_score <= 0:
            q_set = set(query_tokens)
            scores = [
                len(q_set & set(doc_tokens)) / max(1, len(q_set))
                for doc_tokens in tokenized_corpus
            ]
            max_score = max(scores) if scores else 0.0

        scored_items: list[dict[str, Any]] = []
        for chunk, raw_score in zip(corpus_chunks, scores):
            if raw_score <= 0:
                continue
            item = dict(chunk)
            item["bm25_score"] = float(raw_score)
            item["bm25_norm_score"] = float(raw_score / max_score) if max_score > 0 else 0.0
            scored_items.append(item)

        scored_items.sort(key=lambda x: x["bm25_score"], reverse=True)
        return scored_items[:top_k]

    def retrieve(
        self,
        *,
        query: str,
        allowed_access_levels: list[str],
        corpus_chunks: list[dict[str, Any]],
        filters: dict[str, Any] | None = None,
        top_k: int = 5,
        candidate_k: int = 20,
        min_relevance_score: float = 0.22,
        include_superseded: bool = False,
    ) -> dict[str, Any]:
        """Run hybrid retrieval, RRF fusion, reranking, and grounded context assembly."""
        query_vec = self.embedder.embed_query(query)

        dense_hits = self.vector_store.search(
            query_vector=query_vec,
            allowed_access_levels=allowed_access_levels,
            limit=candidate_k,
            filters=filters,
            include_superseded=include_superseded,
        )
        bm25_hits = self._bm25_search(query, corpus_chunks, top_k=candidate_k)

        # Reciprocal Rank Fusion (RRF) keyed by point_id
        merged: dict[str, dict[str, Any]] = {}
        rrf_k = 60.0

        for rank, item in enumerate(dense_hits, start=1):
            pid = str(item["point_id"])
            entry = merged.setdefault(pid, dict(item))
            entry["dense_score"] = item.get("dense_score", 0.0)
            entry["hybrid_score"] = entry.get("hybrid_score", 0.0) + (1.0 / (rrf_k + rank))

        for rank, item in enumerate(bm25_hits, start=1):
            pid = str(item["point_id"])
            entry = merged.setdefault(pid, dict(item))
            entry["bm25_score"] = item.get("bm25_score", 0.0)
            entry["bm25_norm_score"] = item.get("bm25_norm_score", 0.0)
            entry["hybrid_score"] = entry.get("hybrid_score", 0.0) + (1.0 / (rrf_k + rank))

        candidates = list(merged.values())
        candidates.sort(key=lambda x: x.get("hybrid_score", 0.0), reverse=True)
        reranked = self.reranker.rerank(query, candidates[:candidate_k], top_k=top_k)

        # Verify actual evidence threshold
        top_score = reranked[0]["rerank_score"] if reranked else 0.0
        has_lexical_overlap = any(item.get("bm25_score", 0.0) > 0 for item in reranked)
        has_strong_dense = any(item.get("dense_score", 0.0) >= 0.35 for item in reranked)

        insufficient = (
            not reranked
            or top_score < min_relevance_score
            or (not has_lexical_overlap and not has_strong_dense)
        )

        if insufficient:
            return {
                "query": query,
                "insufficient_evidence": True,
                "answer": (
                    "Insufficient evidence was found in the authorized EnterpriseX AI knowledge base "
                    "to answer this query reliably. Please upload relevant manuals/SOPs or refine your search."
                ),
                "context": "",
                "citations": [],
                "results": [],
            }

        citations = []
        context_blocks = []
        for idx, item in enumerate(reranked, start=1):
            citations.append(
                {
                    "citation_index": idx,
                    "document_id": item.get("document_id"),
                    "title": item.get("title"),
                    "version_number": item.get("version_number", 1),
                    "doc_type": item.get("doc_type"),
                    "chunk_index": item.get("chunk_index"),
                    "page_number": item.get("page_number"),
                    "section": item.get("section"),
                    "rerank_score": item.get("rerank_score"),
                    "dense_score": round(float(item.get("dense_score", 0.0)), 4),
                    "bm25_score": round(float(item.get("bm25_score", 0.0)), 4),
                    "excerpt": item.get("text", "")[:280],
                }
            )
            context_blocks.append(
                f'<retrieved_document citation="[{idx}]" title="{item.get("title", "")}" '
                f'section="{item.get("section", "")}" page="{item.get("page_number", "")}">\n'
                f'{item.get("text", "")}\n'
                f"</retrieved_document>"
            )

        assembled_context = "\n\n".join(context_blocks)
        grounded_summary = self._synthesize_grounded_response(reranked, citations)

        return {
            "query": query,
            "insufficient_evidence": False,
            "answer": grounded_summary,
            "context": assembled_context,
            "citations": citations,
            "results": reranked,
        }

    def _synthesize_grounded_response(
        self, chunks: list[dict[str, Any]], citations: list[dict[str, Any]]
    ) -> str:
        """
        Assemble an extractive, strictly cited response from top retrieved passages
        (used directly in Phase 3 and passed as grounded context to LLMs in Phase 4).
        """
        lines = ["Based on the retrieved enterprise knowledge base documents:"]
        for cite, chunk in zip(citations[:3], chunks[:3]):
            snippet = chunk.get("text", "").replace("\n", " ").strip()
            if len(snippet) > 320:
                snippet = snippet[:317] + "..."
            lines.append(
                f"- [{cite['citation_index']}] {cite['title']} (v{cite['version_number']}, "
                f"{cite['section'] or 'Body'}): {snippet}"
            )
        return "\n".join(lines)
