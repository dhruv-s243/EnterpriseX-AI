from django.contrib import admin

from .models import Document, DocumentChunk


@admin.register(Document)
class DocumentAdmin(admin.ModelAdmin):
    list_display = (
        "title",
        "version_number",
        "is_latest",
        "doc_type",
        "access_level",
        "chunk_count",
        "status",
        "injection_flagged",
    )
    list_filter = ("doc_type", "access_level", "is_latest", "status", "injection_flagged")
    search_fields = ("title", "original_filename", "equipment_id")


@admin.register(DocumentChunk)
class DocumentChunkAdmin(admin.ModelAdmin):
    list_display = ("document", "chunk_index", "page_number", "section", "token_estimate")
    list_filter = ("document__doc_type",)
