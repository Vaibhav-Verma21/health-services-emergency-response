import uuid
from django.conf import settings
from django.db import models
from django.utils import timezone

from appointments.models import Appointment
from staff.models import Staff


class TokenStatus(models.TextChoices):
    WAITING = "WAITING", "Waiting"
    CALLED = "CALLED", "Called"
    IN_CONSULTATION = "IN_CONSULTATION", "In Consultation"
    COMPLETED = "COMPLETED", "Completed"
    SKIPPED = "SKIPPED", "Skipped"
    CANCELLED = "CANCELLED", "Cancelled"


class QueueToken(models.Model):
    """Daily OPD queue token with live position and WebSocket broadcast."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    institution_id = models.CharField(
        max_length=64,
        default=getattr(settings, "DEFAULT_INSTITUTION_ID", "campus-main"),
        db_index=True,
    )
    token_date = models.DateField(default=timezone.localdate, db_index=True)
    token_number = models.PositiveIntegerField()
    token_code = models.CharField(max_length=16, db_index=True)
    patient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="queue_tokens",
    )
    doctor = models.ForeignKey(
        Staff,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="queue_tokens",
    )
    appointment = models.ForeignKey(
        Appointment,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="queue_tokens",
    )
    status = models.CharField(
        max_length=20,
        choices=TokenStatus.choices,
        default=TokenStatus.WAITING,
        db_index=True,
    )
    called_at = models.DateTimeField(null=True, blank=True)
    started_at = models.DateTimeField(null=True, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["token_date", "token_number"]
        constraints = [
            models.UniqueConstraint(
                fields=["institution_id", "token_date", "token_number"],
                name="uniq_daily_queue_token_number",
            ),
        ]
        indexes = [
            models.Index(fields=["institution_id", "token_date", "status"]),
        ]

    def __str__(self) -> str:
        return f"{self.token_code} ({self.get_status_display()})"
