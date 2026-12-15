from rest_framework import serializers

from .models import Document


class DocumentSerializer(serializers.ModelSerializer):
    uploaded_by_email = serializers.CharField(
        source="uploaded_by.email", read_only=True, default=None
    )

    class Meta:
        model = Document
        fields = [
            "id",
            "version_group_id",
            "version_number",
            "is_latest",
            "title",
            "original_filename",
            "file_type",
            "file_size_bytes",
            "content_hash",
            "doc_type",
            "access_level",
            "plant_code",
            "department_code",
            "equipment_id",
            "chunk_size",
            "chunk_overlap",
            "chunk_count",
            "status",
            "injection_flagged",
            "metadata",
            "error_message",
            "uploaded_by",
            "uploaded_by_email",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class DocumentUploadSerializer(serializers.Serializer):
    file = serializers.FileField()
    title = serializers.CharField(max_length=200)
    doc_type = serializers.ChoiceField(choices=Document.DocType.choices, default=Document.DocType.GENERAL)
    access_level = serializers.ChoiceField(
        choices=Document.AccessLevel.choices, default=Document.AccessLevel.EMPLOYEE
    )
    plant_code = serializers.CharField(max_length=16, required=False, allow_blank=True, default="")
    department_code = serializers.CharField(max_length=32, required=False, allow_blank=True, default="")
    equipment_id = serializers.CharField(max_length=32, required=False, allow_blank=True, default="")
    chunk_size = serializers.IntegerField(min_value=100, max_value=4000, default=700)
    chunk_overlap = serializers.IntegerField(min_value=0, max_value=1000, default=120)
    replaces_document_id = serializers.UUIDField(required=False, allow_null=True)

    def validate(self, attrs: dict) -> dict:
        if attrs["chunk_overlap"] >= attrs["chunk_size"]:
            raise serializers.ValidationError(
                {"chunk_overlap": "chunk_overlap must be strictly smaller than chunk_size."}
            )
        return attrs


class KnowledgeSearchSerializer(serializers.Serializer):
    query = serializers.CharField(min_length=2, max_length=1000)
    top_k = serializers.IntegerField(min_value=1, max_value=20, default=5)
    min_relevance_score = serializers.FloatField(min_value=0.0, max_value=1.0, default=0.22)
    doc_type = serializers.CharField(required=False, allow_blank=True)
    plant_code = serializers.CharField(required=False, allow_blank=True)
    equipment_id = serializers.CharField(required=False, allow_blank=True)
    include_superseded = serializers.BooleanField(default=False)


class EvaluationCaseSerializer(serializers.Serializer):
    query = serializers.CharField(min_length=2)
    relevant_doc_ids = serializers.ListField(
        child=serializers.UUIDField(), allow_empty=False
    )


class KnowledgeEvaluateSerializer(serializers.Serializer):
    k = serializers.IntegerField(min_value=1, max_value=20, default=5)
    cases = EvaluationCaseSerializer(many=True, allow_empty=False)
