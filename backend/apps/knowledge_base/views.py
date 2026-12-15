from drf_spectacular.utils import extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, MultiPartParser
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import IsEmployeeOrAbove, IsManagerOrAdmin, ReadOnlyOrManagerAdmin

from .models import Document, allowed_access_levels_for_user
from .serializers import (
    DocumentSerializer,
    DocumentUploadSerializer,
    KnowledgeEvaluateSerializer,
    KnowledgeSearchSerializer,
)
from .services import (
    DuplicateDocumentError,
    delete_document_and_vectors,
    evaluate_knowledge_retrieval,
    ingest_document,
    search_knowledge_base,
)


class DocumentViewSet(viewsets.ModelViewSet):
    """
    Manage enterprise documents with RBAC access levels, deduplication, and version history.
    """

    serializer_class = DocumentSerializer
    permission_classes = [ReadOnlyOrManagerAdmin]
    parser_classes = [MultiPartParser, FormParser]
    http_method_names = ["get", "post", "delete", "head", "options"]
    filterset_fields = ["doc_type", "access_level", "plant_code", "equipment_id", "is_latest", "status"]
    search_fields = ["title", "original_filename", "equipment_id"]
    ordering_fields = ["created_at", "title", "version_number"]

    def get_queryset(self):
        allowed = allowed_access_levels_for_user(self.request.user)
        return Document.objects.select_related("uploaded_by").filter(access_level__in=allowed)

    @extend_schema(request=DocumentUploadSerializer, responses={201: DocumentSerializer})
    def create(self, request, *args, **kwargs):
        serializer = DocumentUploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        uploaded_file = data["file"]

        replaces_doc = None
        if data.get("replaces_document_id"):
            replaces_doc = Document.objects.filter(id=data["replaces_document_id"]).first()
            if not replaces_doc:
                return Response(
                    {"replaces_document_id": "Referenced document not found."},
                    status=status.HTTP_404_NOT_FOUND,
                )

        try:
            doc = ingest_document(
                file_bytes=uploaded_file.read(),
                filename=uploaded_file.name,
                title=data["title"],
                uploaded_by=request.user,
                doc_type=data["doc_type"],
                access_level=data["access_level"],
                plant_code=data.get("plant_code", ""),
                department_code=data.get("department_code", ""),
                equipment_id=data.get("equipment_id", ""),
                chunk_size=data["chunk_size"],
                chunk_overlap=data["chunk_overlap"],
                replaces_document=replaces_doc,
            )
        except DuplicateDocumentError as dup:
            return Response(
                {
                    "detail": str(dup),
                    "duplicate_of_id": str(dup.existing_document.id),
                },
                status=status.HTTP_409_CONFLICT,
            )
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        return Response(DocumentSerializer(doc).data, status=status.HTTP_201_CREATED)

    def perform_destroy(self, instance: Document):
        delete_document_and_vectors(instance)

    @action(detail=True, methods=["get"])
    def versions(self, request, pk=None):
        doc = self.get_object()
        allowed = allowed_access_levels_for_user(request.user)
        versions = Document.objects.filter(
            version_group_id=doc.version_group_id, access_level__in=allowed
        ).order_by("-version_number")
        return Response(DocumentSerializer(versions, many=True).data)


class KnowledgeSearchView(APIView):
    """Hybrid RAG search (Qdrant dense + BM25 + Reranking) with strict RBAC and citations."""

    permission_classes = [IsEmployeeOrAbove]

    @extend_schema(request=KnowledgeSearchSerializer, responses={200: dict})
    def post(self, request):
        serializer = KnowledgeSearchSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        filters = {
            k: data.get(k)
            for k in ("doc_type", "plant_code", "equipment_id")
            if data.get(k)
        }
        result = search_knowledge_base(
            user=request.user,
            query=data["query"],
            filters=filters,
            top_k=data["top_k"],
            min_relevance_score=data["min_relevance_score"],
            include_superseded=data["include_superseded"],
        )
        return Response(result, status=status.HTTP_200_OK)


class KnowledgeEvaluateView(APIView):
    """Evaluate retrieval quality (Precision@K, Recall@K, MRR, NDCG@K) on labeled queries."""

    permission_classes = [IsManagerOrAdmin]

    @extend_schema(request=KnowledgeEvaluateSerializer, responses={200: dict})
    def post(self, request):
        serializer = KnowledgeEvaluateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        metrics = evaluate_knowledge_retrieval(
            user=request.user,
            eval_cases=data["cases"],
            k=data["k"],
        )
        return Response(metrics, status=status.HTTP_200_OK)
