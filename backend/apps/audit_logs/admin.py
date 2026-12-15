from django.contrib import admin

from .models import (
    AgentExecutionLog,
    ApprovalHistoryLog,
    AutomationExecutionLog,
    SAPTransactionLog,
    UserActivityLog,
)


@admin.register(UserActivityLog)
class UserActivityLogAdmin(admin.ModelAdmin):
    list_display = ("created_at", "actor_email", "action", "http_method", "path", "status_code")
    list_filter = ("action", "http_method", "status_code")
    search_fields = ("actor_email", "path")


@admin.register(SAPTransactionLog)
class SAPTransactionLogAdmin(admin.ModelAdmin):
    list_display = ("created_at", "sap_module", "operation", "entity_type", "entity_id", "status", "is_simulated")
    list_filter = ("sap_module", "operation", "status", "is_simulated")
    search_fields = ("actor_email", "entity_id", "approval_reference")


@admin.register(AgentExecutionLog)
class AgentExecutionLogAdmin(admin.ModelAdmin):
    list_display = ("created_at", "agent_name", "action", "status", "latency_ms")
    list_filter = ("agent_name", "status")


@admin.register(ApprovalHistoryLog)
class ApprovalHistoryLogAdmin(admin.ModelAdmin):
    list_display = ("created_at", "approval_id", "action_type", "decision", "requested_by_email", "reviewed_by_email")
    list_filter = ("decision", "action_type")


@admin.register(AutomationExecutionLog)
class AutomationExecutionLogAdmin(admin.ModelAdmin):
    list_display = ("created_at", "job_name", "trigger_type", "status", "duration_ms")
    list_filter = ("trigger_type", "status")
