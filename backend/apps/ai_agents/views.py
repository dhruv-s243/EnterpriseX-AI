from drf_spectacular.utils import extend_schema
from rest_framework import status, viewsets
from rest_framework.response import Response
from rest_framework.views import APIView

from ai_engine.agents.tools import TOOL_ALLOWLIST
from apps.accounts.models import Role
from apps.accounts.permissions import IsEmployeeOrAbove, ReadOnlyOrAdmin

from .models import AgentExecutionRun, AgentRegistry, Conversation
from .serializers import (
    AgentExecutionRunSerializer,
    AgentRegistrySerializer,
    ConversationSerializer,
    CopilotExecuteSerializer,
)
from .services import ensure_default_agent_registry, execute_copilot_query


class AgentRegistryViewSet(viewsets.ModelViewSet):
    queryset = AgentRegistry.objects.all()
    serializer_class = AgentRegistrySerializer
    permission_classes = [ReadOnlyOrAdmin]

    def list(self, request, *args, **kwargs):
        ensure_default_agent_registry()
        return super().list(request, *args, **kwargs)


class AgentToolAllowlistView(APIView):
    """Returns registered allowlisted AI tools and their authorized roles."""

    permission_classes = [IsEmployeeOrAbove]

    @extend_schema(responses={200: dict})
    def get(self, request):
        tools = [
            {
                "name": name,
                "operation_type": spec["operation_type"],
                "allowed_roles": sorted(spec["allowed_roles"]),
                "description": spec["description"],
            }
            for name, spec in TOOL_ALLOWLIST.items()
        ]
        return Response({"count": len(tools), "tools": tools})


class ConversationViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = ConversationSerializer
    permission_classes = [IsEmployeeOrAbove]
    queryset = Conversation.objects.none()

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return Conversation.objects.none()
        return Conversation.objects.prefetch_related("messages").filter(user=self.request.user)


class AgentExecutionRunViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = AgentExecutionRunSerializer
    permission_classes = [IsEmployeeOrAbove]
    queryset = AgentExecutionRun.objects.none()
    filterset_fields = ["detected_intent", "status", "approval_required"]
    search_fields = ["user_query", "work_order_draft_number"]

    def get_queryset(self):
        if getattr(self, "swagger_fake_view", False):
            return AgentExecutionRun.objects.none()
        qs = AgentExecutionRun.objects.select_related("user").all()
        if self.request.user.has_role(Role.ADMIN, Role.MANAGER):
            return qs
        return qs.filter(user=self.request.user)


class CopilotExecuteView(APIView):
    """Execute the LangGraph multi-agent pipeline for enterprise automation and Q&A."""

    permission_classes = [IsEmployeeOrAbove]

    @extend_schema(request=CopilotExecuteSerializer, responses={200: dict})
    def post(self, request):
        serializer = CopilotExecuteSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        conv_id = str(data["conversation_id"]) if data.get("conversation_id") else None
        try:
            result = execute_copilot_query(
                user=request.user,
                query=data["query"],
                conversation_id=conv_id,
            )
        except Conversation.DoesNotExist:
            return Response(
                {"conversation_id": "Conversation not found for this user."},
                status=status.HTTP_404_NOT_FOUND,
            )

        return Response(result, status=status.HTTP_200_OK)
