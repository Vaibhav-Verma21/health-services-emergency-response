from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import transaction
from django.db.models import Max
from django.utils import timezone

from accounts.models import UserRole
from .models import QueueToken, TokenStatus


def get_kiosk_snapshot(institution_id: str = "campus-main") -> list[dict]:
    """Return de-identified queue snapshot for public kiosk display (NEVER includes patient PII)."""
    today = timezone.localdate()
    tokens = (
        QueueToken.objects.filter(
            institution_id=institution_id,
            token_date=today,
            status__in=[TokenStatus.WAITING, TokenStatus.CALLED, TokenStatus.IN_CONSULTATION],
        )
        .select_related("doctor")
        .order_by("token_number")[:20]
    )
    return [
        {
            "token_code": t.token_code,
            "status": t.status,
            "status_display": t.get_status_display(),
            "room": t.doctor.consultation_room if t.doctor else "OPD Desk",
            "department": t.doctor.department if t.doctor else "General",
        }
        for t in tokens
    ]


def broadcast_queue_update(institution_id: str = "campus-main") -> None:
    """Broadcast updated queue snapshot to WebSocket subscribers."""
    from django.conf import settings
    # Skip WebSocket broadcast during automated tests to avoid event-loop conflicts
    if getattr(settings, "TESTING", False):
        return
    channel_layer = get_channel_layer()
    if not channel_layer:
        return
    payload = {
        "type": "queue_update",
        "tokens": get_kiosk_snapshot(institution_id),
        "updated_at": timezone.now().isoformat(),
    }
    try:
        async_to_sync(channel_layer.group_send)(f"opd_queue_{institution_id}", payload)
    except Exception:
        # Never break token operations if Redis/channel layer is temporarily unreachable
        pass


@transaction.atomic
def issue_token(*, patient, doctor=None, appointment=None, actor=None, institution_id: str = "campus-main") -> QueueToken:
    """Issue a unique daily OPD token using row locking."""
    if actor and actor.role not in {UserRole.NURSING_STAFF, UserRole.HEALTH_ADMIN, UserRole.STUDENT_STAFF}:
        raise PermissionDenied("Not authorized to issue OPD tokens.")

    today = timezone.localdate()
    # Lock existing rows for today to serialize next token number safely
    last_num = (
        QueueToken.objects.select_for_update()
        .filter(institution_id=institution_id, token_date=today)
        .aggregate(max_num=Max("token_number"))["max_num"]
        or 0
    )
    next_num = last_num + 1
    token_code = f"OPD-{next_num:03d}"

    token = QueueToken.objects.create(
        institution_id=institution_id,
        token_date=today,
        token_number=next_num,
        token_code=token_code,
        patient=patient,
        doctor=doctor,
        appointment=appointment,
        status=TokenStatus.WAITING,
    )
    broadcast_queue_update(institution_id)
    return token


@transaction.atomic
def transition_token(*, token: QueueToken, new_status: str, actor) -> QueueToken:
    """Transition a queue token status with role authorization and timestamps."""
    if new_status not in dict(TokenStatus.choices):
        raise ValidationError("Invalid token status.")

    if actor.role == UserRole.NURSING_STAFF:
        allowed = {
            TokenStatus.WAITING,
            TokenStatus.CALLED,
            TokenStatus.SKIPPED,
            TokenStatus.CANCELLED,
            TokenStatus.IN_CONSULTATION,
            TokenStatus.COMPLETED,
        }
    elif actor.role in {UserRole.MEDICAL_OFFICER, UserRole.HEALTH_ADMIN}:
        allowed = set(dict(TokenStatus.choices).keys())
    else:
        raise PermissionDenied("Only nursing staff, medical officers, or admins can update queue tokens.")

    if new_status not in allowed:
        raise PermissionDenied("Your role cannot set this token status.")

    locked = QueueToken.objects.select_for_update().get(id=token.id)
    now = timezone.now()
    locked.status = new_status
    if new_status == TokenStatus.CALLED and not locked.called_at:
        locked.called_at = now
    elif new_status == TokenStatus.IN_CONSULTATION and not locked.started_at:
        locked.started_at = now
    elif new_status in {TokenStatus.COMPLETED, TokenStatus.SKIPPED, TokenStatus.CANCELLED}:
        locked.completed_at = now
    locked.save()

    if new_status == TokenStatus.CALLED:
        from notifications.services import send_user_notification

        send_user_notification(
            user=locked.patient,
            title="OPD Token Called",
            message=f"Token {locked.token_code} is now called. Please proceed to {locked.doctor.consultation_room if locked.doctor else 'OPD Desk'}.",
            category="QUEUE",
        )

    broadcast_queue_update(locked.institution_id)
    return locked


def get_patient_queue_position(token: QueueToken) -> dict:
    """Calculate live position ahead of a waiting token and estimated wait minutes."""
    if token.status != TokenStatus.WAITING:
        return {"position": 0, "estimated_wait_minutes": 0}
    ahead = QueueToken.objects.filter(
        institution_id=token.institution_id,
        token_date=token.token_date,
        status=TokenStatus.WAITING,
        token_number__lt=token.token_number,
    ).count()
    return {"position": ahead + 1, "estimated_wait_minutes": ahead * 10}
