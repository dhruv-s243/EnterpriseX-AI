import os

from celery import Celery
from celery.schedules import crontab

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

app = Celery("enterprisex_ai")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()

app.conf.beat_schedule = {
    "daily-production-report": {
        "task": "apps.automation.tasks.daily_production_report_task",
        "schedule": crontab(hour=7, minute=0),
    },
    "low-stock-alert-check": {
        "task": "apps.automation.tasks.low_stock_alert_task",
        "schedule": crontab(minute=0, hour="*/4"),
    },
    "vendor-delay-alert-check": {
        "task": "apps.automation.tasks.vendor_delay_alert_task",
        "schedule": crontab(hour=8, minute=30),
    },
    "maintenance-notification-sweep": {
        "task": "apps.automation.tasks.maintenance_notification_task",
        "schedule": crontab(minute=30, hour="*/2"),
    },
    "scheduled-ml-predictions": {
        "task": "apps.automation.tasks.scheduled_ml_predictions_task",
        "schedule": crontab(hour=6, minute=0),
    },
}
