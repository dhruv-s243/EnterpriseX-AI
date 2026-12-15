from django.contrib import admin

from .models import (
    ApprovalRequest,
    AutomationWorkflow,
    GeneratedReport,
    Notification,
    WorkflowExecution,
)

admin.site.register(AutomationWorkflow)
admin.site.register(WorkflowExecution)
admin.site.register(ApprovalRequest)
admin.site.register(Notification)
admin.site.register(GeneratedReport)
