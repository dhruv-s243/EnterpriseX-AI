from typing import Any

from .models import (
    AgentExecutionLog,
    ApprovalHistoryLog,
    AutomationExecutionLog,
    SAPTransactionLog,
    UserActivityLog,
)

SENSITIVE_KEYS = {
    "password",
    "password_confirm",
    "old_password",
    "new_password",
    "new_password_confirm",
    "access",
    "refresh",
    "token",
    "secret",
    "api_key",
    "authorization",
}


def redact_sensitive_data(data: Any) -> Any:
    """Recursively mask sensitive fields before writing audit payloads."""
    if isinstance(data, dict):
        return {
            k: ("***REDACTED***" if str(k).lower() in SENSITIVE_KEYS else redact_sensitive_data(v))
            for k, v in data.items()
        }
    if isinstance(data, list):
        return [redact_sensitive_data(item) for item in data[:50]]
    return data


def log_user_activity(
    *,
    user=None,
    actor_email: str | None = None,
    action: str,
    resource_type: str = "",
    resource_id: str = "",
    http_method: str = "",
    path: str = "",
    status_code: int | None = None,
    ip_address: str | None = None,
    metadata: dict | None = None,
) -> UserActivityLog:
    resolved_user = user if (user and getattr(user, "is_authenticated", False)) else None
    email = actor_email or (resolved_user.email if resolved_user else "anonymous")
    return UserActivityLog.objects.create(
        user=resolved_user,
        actor_email=email,
        action=action,
        resource_type=resource_type,
        resource_id=str(resource_id or ""),
        http_method=http_method,
        path=path[:255],
        status_code=status_code,
        ip_address=ip_address,
        metadata=redact_sensitive_data(metadata or {}),
    )


def log_sap_transaction(
    *,
    actor=None,
    actor_email: str | None = None,
    sap_module: str,
    operation: str,
    endpoint: str,
    entity_type: str,
    entity_id: str = "",
    is_simulated: bool = True,
    approval_reference: str = "",
    status: str = SAPTransactionLog.Status.SUCCESS,
    request_payload: dict | None = None,
    response_summary: dict | None = None,
) -> SAPTransactionLog:
    resolved_user = actor if (actor and getattr(actor, "is_authenticated", False)) else None
    email = actor_email or (resolved_user.email if resolved_user else "system")
    return SAPTransactionLog.objects.create(
        actor=resolved_user,
        actor_email=email,
        sap_module=sap_module,
        operation=operation,
        endpoint=endpoint[:255],
        entity_type=entity_type,
        entity_id=str(entity_id or ""),
        is_simulated=is_simulated,
        approval_reference=approval_reference,
        status=status,
        request_payload=redact_sensitive_data(request_payload or {}),
        response_summary=redact_sensitive_data(response_summary or {}),
    )


def log_agent_execution(
    *,
    user=None,
    conversation_id: str = "",
    agent_name: str,
    action: str,
    input_summary: dict | None = None,
    output_summary: dict | None = None,
    status: str = "SUCCESS",
    latency_ms: int = 0,
    error_message: str = "",
) -> AgentExecutionLog:
    resolved_user = user if (user and getattr(user, "is_authenticated", False)) else None
    return AgentExecutionLog.objects.create(
        user=resolved_user,
        actor_email=resolved_user.email if resolved_user else "system",
        conversation_id=conversation_id,
        agent_name=agent_name,
        action=action,
        input_summary=redact_sensitive_data(input_summary or {}),
        output_summary=redact_sensitive_data(output_summary or {}),
        status=status,
        latency_ms=latency_ms,
        error_message=error_message,
    )


def log_approval_event(
    *,
    approval_id: str,
    requested_by_email: str,
    reviewed_by_email: str = "",
    action_type: str,
    target_system: str = "SAP_MOCK",
    decision: str,
    reason: str = "",
    payload_snapshot: dict | None = None,
) -> ApprovalHistoryLog:
    return ApprovalHistoryLog.objects.create(
        approval_id=str(approval_id),
        requested_by_email=requested_by_email,
        reviewed_by_email=reviewed_by_email,
        action_type=action_type,
        target_system=target_system,
        decision=decision,
        reason=reason,
        payload_snapshot=redact_sensitive_data(payload_snapshot or {}),
    )


def log_automation_execution(
    *,
    job_name: str,
    trigger_type: str = "SCHEDULED",
    idempotency_key: str = "",
    status: str = "SUCCESS",
    details: dict | None = None,
    duration_ms: int = 0,
) -> AutomationExecutionLog:
    return AutomationExecutionLog.objects.create(
        job_name=job_name,
        trigger_type=trigger_type,
        idempotency_key=idempotency_key,
        status=status,
        details=redact_sensitive_data(details or {}),
        duration_ms=duration_ms,
    )
