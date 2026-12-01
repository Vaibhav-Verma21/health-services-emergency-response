import secrets
from datetime import timedelta
from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.conf import settings
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Count, Q
from django.utils import timezone

from accounts.models import User, UserRole
from staff.models import Staff, StaffType
from .models import (
    EmergencyCategory,
    EscalationRule,
    Incident,
    IncidentAssignment,
    IncidentStatus,
    IncidentTimeline,
    Location,
)

ALLOWED_MAGIC_SIGNATURES = {
    "image/jpeg": [b"\xff\xd8\xff"],
    "image/png": [b"\x89PNG\r\n\x1a\n"],
    "application/pdf": [b"%PDF-"],
}


def validate_attachment(uploaded_file) -> None:
    """Validate uploaded attachment by size, MIME type, and file signature (magic bytes)."""
    if not uploaded_file:
        return
    max_bytes = getattr(settings, "MAX_UPLOAD_SIZE_MB", 5) * 1024 * 1024
    if uploaded_file.size > max_bytes:
        raise ValidationError(f"Attachment exceeds maximum size of {getattr(settings, 'MAX_UPLOAD_SIZE_MB', 5)} MB.")

    content_type = getattr(uploaded_file, "content_type", "")
    if content_type not in ALLOWED_MAGIC_SIGNATURES:
        raise ValidationError("Unsupported file type. Only JPEG, PNG, and PDF files are allowed.")

    header = uploaded_file.read(16)
    uploaded_file.seek(0)
    if not any(header.startswith(sig) for sig in ALLOWED_MAGIC_SIGNATURES[content_type]):
        raise ValidationError("File signature does not match declared MIME type.")


def _generate_incident_ref() -> str:
    today_str = timezone.localdate().strftime("%Y%m%d")
    return f"EMG-{today_str}-{secrets.token_hex(3).upper()}"


def _get_escalation_rule(category: EmergencyCategory, tier: int, institution_id: str) -> EscalationRule | None:
    rule = EscalationRule.objects.filter(
        institution_id=institution_id,
        category=category,
        tier=tier,
    ).first()
    if rule:
        return rule
    return EscalationRule.objects.filter(
        institution_id=institution_id,
        category__isnull=True,
        tier=tier,
    ).first()


def _select_on_duty_responder(institution_id: str) -> Staff | None:
    """Pick the on-duty emergency responder with the fewest active incidents."""
    return (
        Staff.objects.filter(
            institution_id=institution_id,
            staff_type=StaffType.EMERGENCY_RESPONDER,
            is_active=True,
            is_on_duty=True,
        )
        .annotate(
            active_load=Count(
                "assigned_incidents",
                filter=Q(assigned_incidents__status__in=[IncidentStatus.ASSIGNED, IncidentStatus.ACKNOWLEDGED, IncidentStatus.EN_ROUTE]),
            )
        )
        .order_by("active_load", "created_at")
        .first()
    )


def broadcast_incident_event(incident: Incident) -> None:
    from django.conf import settings
    # Skip WebSocket broadcast during automated tests to avoid event-loop conflicts
    if getattr(settings, "TESTING", False):
        return
    channel_layer = get_channel_layer()
    if not channel_layer:
        return
    try:
        async_to_sync(channel_layer.group_send)(
            f"emergencies_{incident.institution_id}",
            {
                "type": "incident_update",
                "incident_id": str(incident.id),
                "reference_code": incident.reference_code,
                "status": incident.status,
                "updated_at": timezone.now().isoformat(),
            },
        )
    except Exception:
        pass


@transaction.atomic
def raise_incident(
    *,
    reporter,
    category: EmergencyCategory,
    description: str,
    contact_phone: str = "",
    location: Location | None = None,
    manual_location_note: str = "",
    latitude: float | None = None,
    longitude: float | None = None,
    attachment=None,
    idempotency_key: str | None = None,
    institution_id: str = "campus-main",
) -> Incident:
    """Idempotently create an emergency incident, route to an on-duty responder, and set escalate_at."""
    if idempotency_key:
        existing = Incident.objects.filter(idempotency_key=idempotency_key).first()
        if existing:
            return existing

    if not location and not manual_location_note and (latitude is None or longitude is None):
        raise ValidationError("Please select a campus building/landmark or provide GPS coordinates.")

    if attachment:
        validate_attachment(attachment)

    now = timezone.now()
    rule = _get_escalation_rule(category, tier=1, institution_id=institution_id)
    timeout_sec = rule.ack_timeout_seconds if rule else 120
    escalate_at = now + timedelta(seconds=timeout_sec)

    responder = _select_on_duty_responder(institution_id)

    incident = Incident.objects.create(
        institution_id=institution_id,
        reference_code=_generate_incident_ref(),
        idempotency_key=idempotency_key or None,
        reporter=reporter if getattr(reporter, "is_authenticated", False) else None,
        contact_phone=contact_phone or (getattr(reporter, "phone", "") if reporter else ""),
        category=category,
        description=description.strip(),
        location=location,
        manual_location_note=manual_location_note.strip(),
        latitude=latitude,
        longitude=longitude,
        attachment=attachment,
        status=IncidentStatus.ASSIGNED if responder else IncidentStatus.RAISED,
        assigned_to=responder,
        current_tier=1,
        escalate_at=escalate_at,
        raised_at=now,
        assigned_at=now if responder else None,
    )

    IncidentTimeline.objects.create(
        incident=incident,
        previous_status="",
        new_status=IncidentStatus.RAISED,
        actor=reporter if getattr(reporter, "is_authenticated", False) else None,
        notes="Emergency incident raised",
        created_at=now,
    )

    if responder:
        IncidentAssignment.objects.create(
            incident=incident,
            responder=responder,
            tier=1,
            notes="Auto-routed to on-duty responder",
        )
        IncidentTimeline.objects.create(
            incident=incident,
            previous_status=IncidentStatus.RAISED,
            new_status=IncidentStatus.ASSIGNED,
            actor=None,
            notes=f"Auto-assigned to {responder.user.get_full_name() or responder.user.username}",
            created_at=now,
        )

    from notifications.services import send_emergency_alert

    if responder:
        send_emergency_alert(
            user=responder.user,
            incident=incident,
            message=f"EMERGENCY {incident.reference_code}: {category.name} at {location.name if location else manual_location_note or 'GPS coordinates'}.",
        )
    else:
        admins = User.objects.filter(institution_id=institution_id, role=UserRole.HEALTH_ADMIN, is_active=True)
        for admin_user in admins:
            send_emergency_alert(
                user=admin_user,
                incident=incident,
                message=f"UNASSIGNED EMERGENCY {incident.reference_code}: {category.name}. No responder on duty.",
            )

    broadcast_incident_event(incident)
    return incident


@transaction.atomic
def acknowledge_incident(*, incident: Incident, actor, notes: str = "") -> Incident:
    if actor.role not in {UserRole.EMERGENCY_RESPONDER, UserRole.HEALTH_ADMIN}:
        raise PermissionDenied("Only emergency responders or health admins can acknowledge incidents.")

    locked = Incident.objects.select_for_update().get(id=incident.id)
    if locked.status == IncidentStatus.RESOLVED:
        raise ValidationError("Resolved incidents cannot be acknowledged.")

    prev = locked.status
    now = timezone.now()
    locked.status = IncidentStatus.ACKNOWLEDGED
    locked.acknowledged_at = locked.acknowledged_at or now
    locked.escalate_at = None  # Cancel pending escalation once acknowledged
    locked.save(update_fields=["status", "acknowledged_at", "escalate_at", "updated_at"])

    IncidentTimeline.objects.create(
        incident=locked,
        previous_status=prev,
        new_status=IncidentStatus.ACKNOWLEDGED,
        actor=actor,
        notes=notes or "Incident acknowledged by responder",
        created_at=now,
    )
    broadcast_incident_event(locked)
    return locked


@transaction.atomic
def update_incident_status(*, incident: Incident, new_status: str, actor, notes: str = "") -> Incident:
    if actor.role not in {UserRole.EMERGENCY_RESPONDER, UserRole.HEALTH_ADMIN}:
        raise PermissionDenied("Only emergency responders or health admins can update incident status.")
    if new_status not in dict(IncidentStatus.choices):
        raise ValidationError("Invalid incident status.")

    locked = Incident.objects.select_for_update().get(id=incident.id)
    prev = locked.status
    now = timezone.now()
    locked.status = new_status
    if new_status == IncidentStatus.ACKNOWLEDGED:
        locked.acknowledged_at = locked.acknowledged_at or now
        locked.escalate_at = None
    elif new_status == IncidentStatus.EN_ROUTE:
        locked.acknowledged_at = locked.acknowledged_at or now
        locked.en_route_at = locked.en_route_at or now
        locked.escalate_at = None
    elif new_status == IncidentStatus.ARRIVED:
        locked.arrived_at = locked.arrived_at or now
        locked.escalate_at = None
    elif new_status == IncidentStatus.RESOLVED:
        locked.resolved_at = locked.resolved_at or now
        locked.escalate_at = None
    locked.save()

    IncidentTimeline.objects.create(
        incident=locked,
        previous_status=prev,
        new_status=new_status,
        actor=actor,
        notes=notes,
        created_at=now,
    )
    broadcast_incident_event(locked)
    return locked


@transaction.atomic
def reassign_incident(*, incident: Incident, new_responder: Staff, actor, notes: str = "") -> Incident:
    if actor.role not in {UserRole.HEALTH_ADMIN, UserRole.EMERGENCY_RESPONDER}:
        raise PermissionDenied("Not authorized to reassign incidents.")

    locked = Incident.objects.select_for_update().get(id=incident.id)
    IncidentAssignment.objects.filter(incident=locked, is_active=True).update(is_active=False)
    IncidentAssignment.objects.create(
        incident=locked,
        responder=new_responder,
        assigned_by=actor,
        tier=locked.current_tier,
        notes=notes or "Manual reassignment",
    )
    prev = locked.status
    locked.assigned_to = new_responder
    locked.assigned_at = locked.assigned_at or timezone.now()
    if locked.status == IncidentStatus.RAISED:
        locked.status = IncidentStatus.ASSIGNED
    locked.save()

    IncidentTimeline.objects.create(
        incident=locked,
        previous_status=prev,
        new_status=locked.status,
        actor=actor,
        notes=f"Reassigned to {new_responder.user.get_full_name() or new_responder.user.username}",
    )
    from notifications.services import send_emergency_alert

    send_emergency_alert(
        user=new_responder.user,
        incident=locked,
        message=f"REASSIGNED EMERGENCY {locked.reference_code}: {locked.category.name}.",
    )
    broadcast_incident_event(locked)
    return locked


def process_overdue_escalations() -> int:
    """
    Durable escalation sweeper. Finds overdue unacknowledged incidents in PostgreSQL,
    locks each row with skip_locked=True, advances escalation tier, and updates escalate_at.
    Survives application, Redis, and Celery worker restarts.
    """
    now = timezone.now()
    escalated_count = 0

    with transaction.atomic():
        overdue_incidents = list(
            Incident.objects.select_for_update(skip_locked=True).filter(
                status__in=[IncidentStatus.RAISED, IncidentStatus.ASSIGNED],
                escalate_at__isnull=False,
                escalate_at__lte=now,
            )
        )

        for incident in overdue_incidents:
            next_tier = incident.current_tier + 1
            next_rule = _get_escalation_rule(incident.category, tier=next_tier, institution_id=incident.institution_id)

            incident.current_tier = next_tier
            incident.sla_breached = True
            if next_rule:
                incident.escalate_at = now + timedelta(seconds=next_rule.ack_timeout_seconds)
                target_role = next_rule.target_role
            else:
                incident.escalate_at = None
                target_role = UserRole.HEALTH_ADMIN

            incident.save(update_fields=["current_tier", "sla_breached", "escalate_at", "updated_at"])

            IncidentTimeline.objects.create(
                incident=incident,
                previous_status=incident.status,
                new_status=incident.status,
                actor=None,
                notes=f"Escalated to Tier {next_tier} ({target_role}) due to acknowledgement SLA breach.",
                created_at=now,
            )

            from notifications.services import send_emergency_alert

            targets = User.objects.filter(
                institution_id=incident.institution_id,
                role=target_role,
                is_active=True,
            )
            for target_user in targets:
                send_emergency_alert(
                    user=target_user,
                    incident=incident,
                    message=f"ESCALATION TIER {next_tier} - {incident.reference_code}: Unacknowledged {incident.category.name}.",
                )

            broadcast_incident_event(incident)
            escalated_count += 1

    return escalated_count
