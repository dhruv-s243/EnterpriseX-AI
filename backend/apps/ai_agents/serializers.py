from rest_framework import serializers

from .models import (
    AgentExecutionRun,
    AgentRegistry,
    Conversation,
    ConversationMessage,
)


class AgentRegistrySerializer(serializers.ModelSerializer):
    class Meta:
        model = AgentRegistry
        fields = "__all__"


class ConversationMessageSerializer(serializers.ModelSerializer):
    class Meta:
        model = ConversationMessage
        fields = ["id", "role", "content", "citations", "metadata", "created_at"]


class ConversationSerializer(serializers.ModelSerializer):
    messages = ConversationMessageSerializer(many=True, read_only=True)

    class Meta:
        model = Conversation
        fields = ["id", "title", "created_at", "updated_at", "messages"]


class AgentExecutionRunSerializer(serializers.ModelSerializer):
    user_email = serializers.CharField(source="user.email", read_only=True)

    class Meta:
        model = AgentExecutionRun
        fields = "__all__"


class CopilotExecuteSerializer(serializers.Serializer):
    query = serializers.CharField(min_length=3, max_length=2000)
    conversation_id = serializers.UUIDField(required=False, allow_null=True)
