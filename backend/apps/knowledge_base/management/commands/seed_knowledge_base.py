from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand

from apps.knowledge_base.models import Document
from apps.knowledge_base.services import DuplicateDocumentError, ingest_document


class Command(BaseCommand):
    help = "Ingest sample industrial SOPs, manuals, and policies into the Knowledge Base & Qdrant."

    def handle(self, *args, **options):
        docs_dir = Path(settings.PROJECT_ROOT) / "documents"
        seed_specs = [
            {
                "filename": "CNC_Spindle_Maintenance_SOP.txt",
                "title": "CNC Spindle Thermal & Vibration Maintenance SOP",
                "doc_type": Document.DocType.SOP,
                "access_level": Document.AccessLevel.EMPLOYEE,
                "plant_code": "1000",
                "equipment_id": "EQ-CNC-01",
            },
            {
                "filename": "Hydraulic_Press_Troubleshooting_Manual.txt",
                "title": "600T Hydraulic Stamping Press Troubleshooting Manual",
                "doc_type": Document.DocType.MANUAL,
                "access_level": Document.AccessLevel.EMPLOYEE,
                "plant_code": "1000",
                "equipment_id": "EQ-PRESS-02",
            },
            {
                "filename": "Enterprise_Procurement_Policy.txt",
                "title": "Enterprise Procurement & Inventory Replenishment Policy",
                "doc_type": Document.DocType.PROCUREMENT_POLICY,
                "access_level": Document.AccessLevel.MANAGER,
                "plant_code": "1000",
                "equipment_id": "",
            },
            {
                "filename": "Historical_Downtime_Log.csv",
                "title": "Historical Equipment Downtime & Root Cause Log",
                "doc_type": Document.DocType.MAINTENANCE_REPORT,
                "access_level": Document.AccessLevel.EMPLOYEE,
                "plant_code": "1000",
                "equipment_id": "",
            },
        ]

        ingested = 0
        skipped = 0
        for spec in seed_specs:
            path = docs_dir / spec["filename"]
            if not path.exists():
                self.stderr.write(f"Missing sample document: {path}")
                continue
            try:
                ingest_document(
                    file_bytes=path.read_bytes(),
                    filename=spec["filename"],
                    title=spec["title"],
                    doc_type=spec["doc_type"],
                    access_level=spec["access_level"],
                    plant_code=spec["plant_code"],
                    equipment_id=spec["equipment_id"],
                )
                ingested += 1
            except DuplicateDocumentError:
                skipped += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Knowledge base seed complete: ingested={ingested}, skipped_duplicates={skipped}."
            )
        )
