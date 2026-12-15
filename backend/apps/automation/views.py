from pathlib import Path

from django.conf import settings
from django.db.models import Q
from django.http import FileResponse
from drf_spectacular.utils import extend_schema
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.accounts.permissions import IsEmployeeOrAbove, IsManagerOrAdmin, ReadOnlyOrManagerAdmin

from .models import (
    ApprovalRequest,
    AutomationWorkflow,
    GeneratedReport,
    Notification,
    WorkflowExecution,
)
from .serializers import (
    ApprovalDecisionSerializer,
    ApprovalRequestSerializer,
    AutomationWorkflowSerializer,
    GeneratedReportSerializer,
    NotificationSerializer,
    WorkflowExecutionSerializer,
    WorkflowTriggerSerializer,
)
from .services import decide_approval_request, ensure_default_workflows, execute_workflow


class AutomationWorkflowViewSet(viewsets.ModelViewSet):
    queryset = AutomationWorkflow.objects.all()
    serializer_class = AutomationWorkflowSerializer
    permission_classes = [ReadOnlyOrManagerAdmin]

    def list(self, request, *args, **kwargs):
        ensure_default_workflows()
        return super().list(request, *args, **kwargs)

    @extend_schema(request=WorkflowTriggerSerializer, responses={200: dict})
    @action(detail=True, methods=["post"], permission_classes=[IsManagerOrAdmin])
    def trigger(self, request, pk=None):
        workflow = self.get_object()
        serializer = WorkflowTriggerSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        idem_key = serializer.validated_data.get("idempotency_key") or None
        result = execute_workflow(
            workflow=workflow,
            trigger_type="MANUAL",
            idempotency_key=idem_key,
            triggered_by=request.user,
        )
        return Response(result, status=status.HTTP_200_OK)


class WorkflowExecutionViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = WorkflowExecution.objects.select_related("workflow", "triggered_by").all()
    serializer_class = WorkflowExecutionSerializer
    permission_classes = [IsEmployeeOrAbove]
    filterset_fields = ["workflow", "status", "trigger_type"]


class ApprovalRequestViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = ApprovalRequest.objects.select_related("requested_by", "reviewed_by").all()
    serializer_class = ApprovalRequestSerializer
    permission_classes = [IsEmployeeOrAbove]
    filterset_fields = ["status", "action_type", "target_entity_type"]
    search_fields = ["approval_reference", "title", "target_entity_id"]

    @extend_schema(request=ApprovalDecisionSerializer, responses={200: dict})
    @action(detail=True, methods=["post"], permission_classes=[IsManagerOrAdmin])
    def decide(self, request, pk=None):
        approval = self.get_object()
        serializer = ApprovalDecisionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            result = decide_approval_request(
                approval=approval,
                reviewer=request.user,
                decision=data["decision"],
                reason=data.get("reason", ""),
            )
        except ValueError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(result, status=status.HTTP_200_OK)


class NotificationViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = NotificationSerializer
    permission_classes = [IsEmployeeOrAbove]
    queryset = Notification.objects.none()
    filterset_fields = ["category", "severity", "is_read"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Notification.objects.none()
        user = self.request.user
        return Notification.objects.filter(
            Q(recipient=user) | Q(recipient__isnull=True, target_role__in=[user.role, ""])
        )

    @extend_schema(request=None, responses={200: NotificationSerializer})
    @action(detail=True, methods=["post"])
    def read(self, request, pk=None):
        notif = self.get_object()
        notif.is_read = True
        notif.save(update_fields=["is_read"])
        return Response(self.get_serializer(notif).data)


class GeneratedReportViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = GeneratedReport.objects.select_related("created_by").all()
    serializer_class = GeneratedReportSerializer
    permission_classes = [IsEmployeeOrAbove]
    filterset_fields = ["report_type", "file_format"]
    search_fields = ["title"]

    @action(detail=True, methods=["get"])
    def download(self, request, pk=None):
        report = self.get_object()
        full_path = (Path(settings.MEDIA_ROOT) / report.file_path).resolve()
        media_root = Path(settings.MEDIA_ROOT).resolve()
        if media_root not in full_path.parents or not full_path.exists():
            return Response({"detail": "Report file not found."}, status=status.HTTP_404_NOT_FOUND)
        return FileResponse(
            open(full_path, "rb"),
            as_attachment=True,
            filename=full_path.name,
        )
