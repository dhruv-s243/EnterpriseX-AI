from rest_framework import serializers

from .models import (
    AgentExecutionLog,
    ApprovalHistoryLog,
    AutomationExecutionLog,
    SAPTransactionLog,
    UserActivityLog,
)


class UserActivityLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = UserActivityLog
        fields = "__all__"
        read_only_fields = [f.name for f in UserActivityLog._meta.fields]


class SAPTransactionLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = SAPTransactionLog
        fields = "__all__"
        read_only_fields = [f.name for f in SAPTransactionLog._meta.fields]


class AgentExecutionLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = AgentExecutionLog
        fields = "__all__"
        read_only_fields = [f.name for f in AgentExecutionLog._meta.fields]


class ApprovalHistoryLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = ApprovalHistoryLog
        fields = "__all__"
        read_only_fields = [f.name for f in ApprovalHistoryLog._meta.fields]


class AutomationExecutionLogSerializer(serializers.ModelSerializer):
    class Meta:
        model = AutomationExecutionLog
        fields = "__all__"
        read_only_fields = [f.name for f in AutomationExecutionLog._meta.fields]
