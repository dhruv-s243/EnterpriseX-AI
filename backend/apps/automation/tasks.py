from celery import shared_task
from django.utils import timezone

from .models import AutomationWorkflow
from .services import ensure_default_workflows, execute_workflow


def _run_by_job_type(job_type: str, trigger_type: str = "SCHEDULED", idempotency_key: str | None = None):
    ensure_default_workflows()
    wf = AutomationWorkflow.objects.get(job_type=job_type)
    if not wf.is_enabled:
        return {"workflow": wf.name, "status": "DISABLED"}
    key = idempotency_key or f"{job_type}:{timezone.localdate().isoformat()}"
    return execute_workflow(workflow=wf, trigger_type=trigger_type, idempotency_key=key)


@shared_task(name="apps.automation.tasks.daily_production_report_task")
def daily_production_report_task(idempotency_key: str | None = None):
    return _run_by_job_type(
        AutomationWorkflow.JobType.DAILY_PRODUCTION_REPORT,
        idempotency_key=idempotency_key,
    )


@shared_task(name="apps.automation.tasks.low_stock_alert_task")
def low_stock_alert_task(idempotency_key: str | None = None):
    return _run_by_job_type(
        AutomationWorkflow.JobType.LOW_STOCK_ALERT,
        idempotency_key=idempotency_key,
    )


@shared_task(name="apps.automation.tasks.vendor_delay_alert_task")
def vendor_delay_alert_task(idempotency_key: str | None = None):
    return _run_by_job_type(
        AutomationWorkflow.JobType.VENDOR_DELAY_ALERT,
        idempotency_key=idempotency_key,
    )


@shared_task(name="apps.automation.tasks.maintenance_notification_task")
def maintenance_notification_task(idempotency_key: str | None = None):
    return _run_by_job_type(
        AutomationWorkflow.JobType.MAINTENANCE_ALERT_CHECK,
        idempotency_key=idempotency_key,
    )


@shared_task(name="apps.automation.tasks.scheduled_ml_predictions_task")
def scheduled_ml_predictions_task(idempotency_key: str | None = None):
    return _run_by_job_type(
        AutomationWorkflow.JobType.SCHEDULED_ML_PREDICTION,
        idempotency_key=idempotency_key,
    )
