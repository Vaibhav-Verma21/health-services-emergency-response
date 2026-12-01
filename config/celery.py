import os
from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.dev")

app = Celery("campus_health")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()

# Periodic tasks: Celery Beat sweeper every 30 seconds for durable escalation
app.conf.beat_schedule = {
    "sweep-overdue-emergency-escalations-30s": {
        "task": "emergencies.tasks.sweep_overdue_escalations",
        "schedule": 30.0,
    },
}
