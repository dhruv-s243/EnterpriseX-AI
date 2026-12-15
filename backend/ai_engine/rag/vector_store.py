import os
from pathlib import Path
from typing import Any
import uuid

from qdrant_client import QdrantClient
from qdrant_client.http import models as qmodels


class QdrantVectorStore:
    """
    Qdrant wrapper supporting both local embedded storage (no Docker required)
    and remote Qdrant server mode (Docker / production).
    """

    def __init__(
        self,
        *,
        collection_name: str | None = None,
        vector_size: int = 384,
        mode: str | None = None,
        local_path: str | None = None,
        host: str | None = None,
        port: int | None = None,
        client: QdrantClient | None = None,
    ):
        self.collection_name = collection_name or os.getenv(
            "QDRANT_COLLECTION_NAME", "enterprisex_knowledge"
        )
        self.vector_size = vector_size

        if client is not None:
            self.client = client
        else:
            resolved_mode = (mode or os.getenv("QDRANT_MODE", "local")).strip().lower()
            if resolved_mode == "memory":
                self.client = QdrantClient(location=":memory:")
            elif resolved_mode == "server":
                self.client = QdrantClient(
                    host=host or os.getenv("QDRANT_HOST", "localhost"),
                    port=port or int(os.getenv("QDRANT_PORT", "6333")),
                )
            else:
                path = local_path or os.getenv(
                    "QDRANT_LOCAL_PATH",
                    str(Path(__file__).resolve().parents[2] / "qdrant_storage"),
                )
                Path(path).mkdir(parents=True, exist_ok=True)
                self.client = QdrantClient(path=path)

        self.ensure_collection()

    def ensure_collection(self) -> None:
        if not self.client.collection_exists(self.collection_name):
            self.client.create_collection(
                collection_name=self.collection_name,
                vectors_config=qmodels.VectorParams(
                    size=self.vector_size,
                    distance=qmodels.Distance.COSINE,
                ),
            )

    def upsert_chunks(self, records: list[dict[str, Any]]) -> int:
        """
        Upsert embedded chunks into Qdrant.
        Each record must contain: 'point_id', 'vector', and 'payload'.
        """
        if not records:
            return 0
        points = [
            qmodels.PointStruct(
                id=str(uuid.UUID(str(rec["point_id"]))),
                vector=rec["vector"],
                payload=rec["payload"],
            )
            for rec in records
        ]
        self.client.upsert(collection_name=self.collection_name, points=points, wait=True)
        return len(points)

    def mark_document_superseded(self, document_id: str) -> None:
        """Mark all vectors for a previous document version as is_latest=False."""
        self.client.set_payload(
            collection_name=self.collection_name,
            payload={"is_latest": False},
            points=qmodels.FilterSelector(
                filter=qmodels.Filter(
                    must=[
                        qmodels.FieldCondition(
                            key="document_id",
                            match=qmodels.MatchValue(value=str(document_id)),
                        )
                    ]
                )
            ),
            wait=True,
        )

    def delete_document(self, document_id: str) -> None:
        self.client.delete(
            collection_name=self.collection_name,
            points_selector=qmodels.FilterSelector(
                filter=qmodels.Filter(
                    must=[
                        qmodels.FieldCondition(
                            key="document_id",
                            match=qmodels.MatchValue(value=str(document_id)),
                        )
                    ]
                )
            ),
            wait=True,
        )

    def search(
        self,
        *,
        query_vector: list[float],
        allowed_access_levels: list[str],
        limit: int = 20,
        filters: dict[str, Any] | None = None,
        include_superseded: bool = False,
    ) -> list[dict[str, Any]]:
        """Execute dense similarity search with strict RBAC and metadata filtering."""
        must_conditions: list[qmodels.Condition] = [
            qmodels.FieldCondition(
                key="access_level",
                match=qmodels.MatchAny(any=list(allowed_access_levels)),
            )
        ]
        if not include_superseded:
            must_conditions.append(
                qmodels.FieldCondition(
                    key="is_latest",
                    match=qmodels.MatchValue(value=True),
                )
            )

        for key, value in (filters or {}).items():
            if value is not None and value != "":
                must_conditions.append(
                    qmodels.FieldCondition(
                        key=key,
                        match=qmodels.MatchValue(value=str(value)),
                    )
                )

        response = self.client.query_points(
            collection_name=self.collection_name,
            query=query_vector,
            query_filter=qmodels.Filter(must=must_conditions),
            limit=limit,
            with_payload=True,
        )
        return [
            {
                "point_id": str(pt.id),
                "dense_score": float(pt.score),
                **(pt.payload or {}),
            }
            for pt in response.points
        ]
