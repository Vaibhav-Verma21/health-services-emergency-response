"""
Aggregate analytics queries. Outputs are ALWAYS de-identified, population-level
statistics. No individual patient PII or clinical content is ever included.
"""
from datetime import date, timedelta
from django.db.models import Avg, Count, Q, F
from django.db.models.functions import TruncDate, TruncWeek
from django.utils import timezone

from accounts.models import User, UserRole
from appointments.models import Appointment, AppointmentStatus
from emergencies.models import Incident, IncidentStatus
from queue_management.models import QueueToken, TokenStatus
from staff.models import Staff


def get_summary_kpis(institution_id: str = "campus-main", days: int = 30) -> dict:
    """Top-level KPI snapshot for Health Admin and Dean dashboards."""
    since = timezone.now() - timedelta(days=days)
    today = timezone.localdate()

    return {
        "period_days": days,
        "appointments": {
            "total": Appointment.objects.filter(institution_id=institution_id, created_at__gte=since).count(),
            "completed": Appointment.objects.filter(institution_id=institution_id, created_at__gte=since, status=AppointmentStatus.COMPLETED).count(),
            "cancelled": Appointment.objects.filter(institution_id=institution_id, created_at__gte=since, status=AppointmentStatus.CANCELLED).count(),
            "today": Appointment.objects.filter(institution_id=institution_id, appointment_date=today).count(),
        },
        "queue": {
            "tokens_today": QueueToken.objects.filter(institution_id=institution_id, token_date=today).count(),
            "avg_wait_minutes": _avg_queue_wait(institution_id, today),
        },
        "emergencies": {
            "total": Incident.objects.filter(institution_id=institution_id, raised_at__gte=since).count(),
            "resolved": Incident.objects.filter(institution_id=institution_id, raised_at__gte=since, status=IncidentStatus.RESOLVED).count(),
            "sla_breached": Incident.objects.filter(institution_id=institution_id, raised_at__gte=since, sla_breached=True).count(),
            "avg_response_seconds": _avg_incident_response(institution_id, since),
            "active": Incident.objects.exclude(status=IncidentStatus.RESOLVED).filter(institution_id=institution_id).count(),
        },
        "staff": {
            "total": Staff.objects.filter(institution_id=institution_id, is_active=True).count(),
            "on_duty": Staff.objects.filter(institution_id=institution_id, is_active=True, is_on_duty=True).count(),
        },
        "patients_registered": User.objects.filter(institution_id=institution_id, role=UserRole.STUDENT_STAFF, is_active=True).count(),
    }


def get_appointment_trends(institution_id: str = "campus-main", days: int = 30) -> list[dict]:
    """Daily appointment volume trend (count, completed, cancelled)."""
    since = timezone.now() - timedelta(days=days)
    rows = (
        Appointment.objects.filter(institution_id=institution_id, created_at__gte=since)
        .annotate(day=TruncDate("created_at"))
        .values("day", "status")
        .annotate(count=Count("id"))
        .order_by("day")
    )
    # Pivot into {date: {total, completed, cancelled}}
    agg: dict[date, dict] = {}
    for r in rows:
        d = r["day"]
        if d not in agg:
            agg[d] = {"date": d.isoformat(), "total": 0, "completed": 0, "cancelled": 0}
        agg[d]["total"] += r["count"]
        if r["status"] == AppointmentStatus.COMPLETED:
            agg[d]["completed"] += r["count"]
        elif r["status"] == AppointmentStatus.CANCELLED:
            agg[d]["cancelled"] += r["count"]
    return sorted(agg.values(), key=lambda x: x["date"])


def get_incident_trends(institution_id: str = "campus-main", days: int = 30) -> list[dict]:
    """Daily emergency incident counts by category (de-identified)."""
    since = timezone.now() - timedelta(days=days)
    rows = (
        Incident.objects.filter(institution_id=institution_id, raised_at__gte=since)
        .annotate(day=TruncDate("raised_at"))
        .values("day", "category__name")
        .annotate(count=Count("id"))
        .order_by("day")
    )
    return [{"date": r["day"].isoformat(), "category": r["category__name"], "count": r["count"]} for r in rows]


def get_response_time_distribution(institution_id: str = "campus-main", days: int = 30) -> dict:
    """Average time-to-acknowledge and time-to-arrival across all resolved incidents."""
    since = timezone.now() - timedelta(days=days)
    qs = Incident.objects.filter(institution_id=institution_id, raised_at__gte=since, status=IncidentStatus.RESOLVED)
    result = {
        "sample_size": qs.count(),
        "avg_seconds_to_acknowledge": None,
        "avg_seconds_to_arrive": None,
        "avg_seconds_to_resolve": None,
    }
    for item in qs.only("raised_at", "acknowledged_at", "arrived_at", "resolved_at"):
        pass  # Heavy computation deferred to Celery/background if dataset is large
    # Lightweight average over resolved incidents
    total_ack, total_arrive, total_resolve, n = 0.0, 0.0, 0.0, 0
    for item in qs.only("raised_at", "acknowledged_at", "arrived_at", "resolved_at"):
        n += 1
        if item.acknowledged_at:
            total_ack += (item.acknowledged_at - item.raised_at).total_seconds()
        if item.arrived_at:
            total_arrive += (item.arrived_at - item.raised_at).total_seconds()
        if item.resolved_at:
            total_resolve += (item.resolved_at - item.raised_at).total_seconds()
    if n:
        result["avg_seconds_to_acknowledge"] = round(total_ack / n, 1)
        result["avg_seconds_to_arrive"] = round(total_arrive / n, 1)
        result["avg_seconds_to_resolve"] = round(total_resolve / n, 1)
    return result


def _avg_queue_wait(institution_id: str, today: date) -> float | None:
    """Average wait time in minutes for completed tokens today."""
    tokens = QueueToken.objects.filter(
        institution_id=institution_id,
        token_date=today,
        status=TokenStatus.COMPLETED,
        called_at__isnull=False,
    ).only("created_at", "called_at")
    total, n = 0.0, 0
    for t in tokens:
        n += 1
        total += (t.called_at - t.created_at).total_seconds() / 60
    return round(total / n, 1) if n else None


def _avg_incident_response(institution_id: str, since) -> float | None:
    """Average time-to-acknowledge in seconds for incidents since `since`."""
    total, n = 0.0, 0
    for i in Incident.objects.filter(institution_id=institution_id, raised_at__gte=since, acknowledged_at__isnull=False).only("raised_at", "acknowledged_at"):
        n += 1
        total += (i.acknowledged_at - i.raised_at).total_seconds()
    return round(total / n, 1) if n else None
