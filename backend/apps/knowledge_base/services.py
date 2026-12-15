from typing import Any
import uuid

from django.core.files.base import ContentFile
from django.db import transaction

from ai_engine.embeddings import BaseEmbeddingProvider, get_embedding_provider
from ai_engine.rag.chunking import semantic_chunk_segments
from ai_engine.rag.evaluation import EvaluationCase, RetrievalEvaluator
from ai_engine.rag.extractors import extract_text_segments
from ai_engine.rag.pipeline import RAGPipeline
from ai_engine.rag.reranker import BaseReranker, get_reranker
from ai_engine.rag.security import compute_sha256, validate_uploaded_file
from ai_engine.rag.vector_store import QdrantVectorStore

from .models import Document, DocumentChunk, allowed_access_levels_for_user


class DuplicateDocumentError(Exception):
    """Raised when an identical document content hash already exists as a latest version."""

    def __init__(self, existing_document: Document):
        self.existing_document = existing_document
        super().__init__(
            f"Duplicate document detected: matches '{existing_document.title}' "
            f"(v{existing_document.version_number}, id={existing_document.id})."
        )


def _get_rag_components(
    *,
    embedder: BaseEmbeddingProvider | None = None,
    vector_store: QdrantVectorStore | None = None,
    reranker: BaseReranker | None = None,
) -> tuple[BaseEmbeddingProvider, QdrantVectorStore, BaseReranker]:
    emb = embedder or get_embedding_provider()
    vs = vector_store or QdrantVectorStore(vector_size=emb.dimension)
    rr = reranker or get_reranker()
    return emb, vs, rr


@transaction.atomic
def ingest_document(
    *,
    file_bytes: bytes,
    filename: str,
    title: str,
    uploaded_by=None,
    doc_type: str = Document.DocType.GENERAL,
    access_level: str = Document.AccessLevel.EMPLOYEE,
    plant_code: str = "",
    department_code: str = "",
    equipment_id: str = "",
    chunk_size: int = 700,
    chunk_overlap: int = 120,
    replaces_document: Document | None = None,
    auto_version_by_title: bool = True,
    metadata: dict[str, Any] | None = None,
    embedder: BaseEmbeddingProvider | None = None,
    vector_store: QdrantVectorStore | None = None,
) -> Document:
    """
    Validate, deduplicate, version, extract, chunk, embed, and index a document into Qdrant.
    """
    safe_name, file_type = validate_uploaded_file(filename, len(file_bytes))
    content_hash = compute_sha256(file_bytes)

    existing_same_hash = Document.objects.filter(content_hash=content_hash, is_latest=True).first()
    if existing_same_hash:
        raise DuplicateDocumentError(existing_same_hash)

    version_group_id = uuid.uuid4()
    version_number = 1

    prev_doc = replaces_document
    if prev_doc is None and auto_version_by_title:
        prev_doc = Document.objects.filter(title__iexact=title.strip(), is_latest=True).first()

    emb, vs, _ = _get_rag_components(embedder=embedder, vector_store=vector_store)

    if prev_doc is not None:
        version_group_id = prev_doc.version_group_id
        latest_in_group = (
            Document.objects.filter(version_group_id=version_group_id)
            .order_by("-version_number")
            .first()
        )
        version_number = (latest_in_group.version_number if latest_in_group else prev_doc.version_number) + 1
        Document.objects.filter(version_group_id=version_group_id, is_latest=True).update(
            is_latest=False
        )
        vs.mark_document_superseded(str(prev_doc.id))

    doc = Document(
        version_group_id=version_group_id,
        version_number=version_number,
        is_latest=True,
        title=title.strip(),
        original_filename=safe_name,
        file_type=file_type,
        file_size_bytes=len(file_bytes),
        content_hash=content_hash,
        doc_type=doc_type,
        access_level=access_level,
        plant_code=plant_code,
        department_code=department_code,
        equipment_id=equipment_id,
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
        status=Document.Status.PENDING,
        metadata=metadata or {},
        uploaded_by=uploaded_by if (uploaded_by and getattr(uploaded_by, "is_authenticated", False)) else None,
    )
    doc.file.save(safe_name, ContentFile(file_bytes), save=False)
    doc.save()

    try:
        segments = extract_text_segments(file_bytes, file_type, filename=safe_name)
        chunks = semantic_chunk_segments(
            segments, chunk_size=chunk_size, chunk_overlap=chunk_overlap
        )
        if not chunks:
            raise ValueError("No extractable text content was found in the uploaded file.")

        vectors = emb.embed_documents([c.text for c in chunks])
        chunk_models: list[DocumentChunk] = []
        qdrant_records: list[dict[str, Any]] = []
        any_injection = False

        for chunk, vec in zip(chunks, vectors):
            point_id = uuid.uuid4()
            if chunk.injection_flags:
                any_injection = True
            chunk_models.append(
                DocumentChunk(
                    id=point_id,
                    document=doc,
                    chunk_index=chunk.chunk_index,
                    page_number=chunk.page_number,
                    section=chunk.section[:200],
                    text=chunk.text,
                    token_estimate=chunk.token_estimate,
                    injection_flags=chunk.injection_flags,
                    qdrant_point_id=point_id,
                )
            )
            qdrant_records.append(
                {
                    "point_id": str(point_id),
                    "vector": vec,
                    "payload": {
                        "document_id": str(doc.id),
                        "version_group_id": str(doc.version_group_id),
                        "version_number": doc.version_number,
                        "is_latest": True,
                        "title": doc.title,
                        "doc_type": doc.doc_type,
                        "access_level": doc.access_level,
                        "plant_code": doc.plant_code,
                        "department_code": doc.department_code,
                        "equipment_id": doc.equipment_id,
                        "chunk_index": chunk.chunk_index,
                        "page_number": chunk.page_number,
                        "section": chunk.section,
                        "text": chunk.text,
                        "injection_flags": chunk.injection_flags,
                    },
                }
            )

        DocumentChunk.objects.bulk_create(chunk_models)
        vs.upsert_chunks(qdrant_records)

        doc.chunk_count = len(chunk_models)
        doc.injection_flagged = any_injection
        doc.status = Document.Status.INDEXED
        doc.save(update_fields=["chunk_count", "injection_flagged", "status", "updated_at"])
        return doc
    except Exception as exc:
        doc.status = Document.Status.FAILED
        doc.error_message = str(exc)
        doc.save(update_fields=["status", "error_message", "updated_at"])
        raise


def _load_authorized_chunks(
    *,
    allowed_levels: list[str],
    filters: dict[str, Any] | None = None,
    include_superseded: bool = False,
) -> list[dict[str, Any]]:
    qs = DocumentChunk.objects.select_related("document").filter(
        document__access_level__in=allowed_levels,
        document__status=Document.Status.INDEXED,
    )
    if not include_superseded:
        qs = qs.filter(document__is_latest=True)

    for key, val in (filters or {}).items():
        if val is not None and val != "":
            if key in {"doc_type", "plant_code", "department_code", "equipment_id"}:
                qs = qs.filter(**{f"document__{key}": val})

    return [
        {
            "point_id": str(c.qdrant_point_id),
            "document_id": str(c.document_id),
            "version_group_id": str(c.document.version_group_id),
            "version_number": c.document.version_number,
            "is_latest": c.document.is_latest,
            "title": c.document.title,
            "doc_type": c.document.doc_type,
            "access_level": c.document.access_level,
            "plant_code": c.document.plant_code,
            "equipment_id": c.document.equipment_id,
            "chunk_index": c.chunk_index,
            "page_number": c.page_number,
            "section": c.section,
            "text": c.text,
        }
        for c in qs
    ]


def search_knowledge_base(
    *,
    user,
    query: str,
    filters: dict[str, Any] | None = None,
    top_k: int = 5,
    min_relevance_score: float = 0.22,
    include_superseded: bool = False,
    embedder: BaseEmbeddingProvider | None = None,
    vector_store: QdrantVectorStore | None = None,
    reranker: BaseReranker | None = None,
) -> dict[str, Any]:
    """Execute RBAC-enforced hybrid RAG search against the knowledge base."""
    allowed_levels = allowed_access_levels_for_user(user)
    if not allowed_levels:
        return {
            "query": query,
            "insufficient_evidence": True,
            "answer": "User is not authorized to search enterprise documents.",
            "context": "",
            "citations": [],
            "results": [],
        }

    emb, vs, rr = _get_rag_components(
        embedder=embedder, vector_store=vector_store, reranker=reranker
    )
    corpus_chunks = _load_authorized_chunks(
        allowed_levels=allowed_levels,
        filters=filters,
        include_superseded=include_superseded,
    )
    pipeline = RAGPipeline(embedder=emb, vector_store=vs, reranker=rr)
    return pipeline.retrieve(
        query=query,
        allowed_access_levels=allowed_levels,
        corpus_chunks=corpus_chunks,
        filters=filters,
        top_k=top_k,
        min_relevance_score=min_relevance_score,
        include_superseded=include_superseded,
    )


def delete_document_and_vectors(
    doc: Document,
    *,
    vector_store: QdrantVectorStore | None = None,
    embedder: BaseEmbeddingProvider | None = None,
) -> None:
    _, vs, _ = _get_rag_components(embedder=embedder, vector_store=vector_store)
    vs.delete_document(str(doc.id))
    doc.delete()


def evaluate_knowledge_retrieval(
    *,
    user,
    eval_cases: list[dict[str, Any]],
    k: int = 5,
    embedder: BaseEmbeddingProvider | None = None,
    vector_store: QdrantVectorStore | None = None,
    reranker: BaseReranker | None = None,
) -> dict[str, Any]:
    """Evaluate retrieval quality (Precision@K, Recall@K, MRR, NDCG@K) on labeled queries."""
    cases = [
        EvaluationCase(
            query=item["query"],
            relevant_doc_ids={str(x) for x in item.get("relevant_doc_ids", [])},
        )
        for item in eval_cases
    ]

    def _retriever(q: str, top_k: int) -> list[str]:
        res = search_knowledge_base(
            user=user,
            query=q,
            top_k=top_k,
            min_relevance_score=0.0,
            embedder=embedder,
            vector_store=vector_store,
            reranker=reranker,
        )
        return [str(c["document_id"]) for c in res.get("citations", [])]

    return RetrievalEvaluator.evaluate(cases, _retriever, k=k)
