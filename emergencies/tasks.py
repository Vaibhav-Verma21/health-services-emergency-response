from celery import shared_task

from .services import process_overdue_escalations


@shared_task(name="emergencies.tasks.sweep_overdue_escalations")
def sweep_overdue_escalations() -> int:
    """Celery Beat task executed every 30s to process overdue unacknowledged incidents."""
    return process_overdue_escalations()
