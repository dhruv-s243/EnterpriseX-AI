from dataclasses import dataclass
import math
from typing import Callable


@dataclass
class EvaluationCase:
    query: str
    relevant_doc_ids: set[str]


class RetrievalEvaluator:
    """Computes Precision@K, Recall@K, MRR, and NDCG@K over retrieval evaluation cases."""

    @staticmethod
    def evaluate(
        cases: list[EvaluationCase],
        retriever_fn: Callable[[str, int], list[str]],
        k: int = 5,
    ) -> dict[str, float | int]:
        if not cases:
            return {"num_cases": 0, "k": k, "precision_at_k": 0.0, "recall_at_k": 0.0, "mrr": 0.0, "ndcg_at_k": 0.0}

        precisions: list[float] = []
        recalls: list[float] = []
        mrrs: list[float] = []
        ndcgs: list[float] = []

        for case in cases:
            retrieved_ids = retriever_fn(case.query, k)
            # Deduplicate doc IDs while preserving rank order
            seen: set[str] = set()
            unique_docs: list[str] = []
            for doc_id in retrieved_ids:
                if doc_id not in seen:
                    seen.add(doc_id)
                    unique_docs.append(doc_id)
            top_docs = unique_docs[:k]

            hits = [1 if doc_id in case.relevant_doc_ids else 0 for doc_id in top_docs]
            precisions.append(sum(hits) / k)
            recalls.append(sum(hits) / max(1, len(case.relevant_doc_ids)))

            rr = 0.0
            for rank, is_rel in enumerate(hits, start=1):
                if is_rel:
                    rr = 1.0 / rank
                    break
            mrrs.append(rr)

            dcg = sum(rel / math.log2(rank + 1) for rank, rel in enumerate(hits, start=1))
            ideal_hits = min(len(case.relevant_doc_ids), k)
            idcg = sum(1.0 / math.log2(rank + 1) for rank in range(1, ideal_hits + 1))
            ndcgs.append(dcg / idcg if idcg > 0 else 0.0)

        n = len(cases)
        return {
            "num_cases": n,
            "k": k,
            "precision_at_k": round(sum(precisions) / n, 4),
            "recall_at_k": round(sum(recalls) / n, 4),
            "mrr": round(sum(mrrs) / n, 4),
            "ndcg_at_k": round(sum(ndcgs) / n, 4),
        }
