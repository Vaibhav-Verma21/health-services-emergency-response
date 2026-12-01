import uuid
from django.conf import settings
from django.db import models
from django.db.models import Q

from staff.models import AvailabilitySlot, Staff


class AppointmentStatus(models.TextChoices):
    PENDING = "PENDING", "Pending"
    CONFIRMED = "CONFIRMED", "Confirmed"
    CHECKED_IN = "CHECKED_IN", "Checked In"
    COMPLETED = "COMPLETED", "Completed"
    CANCELLED = "CANCELLED", "Cancelled"
    NO_SHOW = "NO_SHOW", "No Show"


ACTIVE_APPOINTMENT_STATUSES = [
    AppointmentStatus.PENDING,
    AppointmentStatus.CONFIRMED,
    AppointmentStatus.CHECKED_IN,
    AppointmentStatus.COMPLETED,
]


class Appointment(models.Model):
    """Scheduled medical officer appointment with DB-enforced anti-double-booking."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    institution_id = models.CharField(
        max_length=64,
        default=getattr(settings, "DEFAULT_INSTITUTION_ID", "campus-main"),
        db_index=True,
    )
    reference_code = models.CharField(max_length=32, unique=True, db_index=True)
    patient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="appointments",
    )
    doctor = models.ForeignKey(
        Staff,
        on_delete=models.PROTECT,
        related_name="appointments",
    )
    slot = models.ForeignKey(
        AvailabilitySlot,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="appointments",
    )
    appointment_date = models.DateField(db_index=True)
    start_time = models.TimeField()
    end_time = models.TimeField()
    status = models.CharField(
        max_length=20,
        choices=AppointmentStatus.choices,
        default=AppointmentStatus.CONFIRMED,
        db_index=True,
    )
    reason = models.CharField(max_length=255, blank=True, default="")
    history = models.JSONField(default=list, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-appointment_date", "start_time"]
        constraints = [
            models.UniqueConstraint(
                fields=["doctor", "appointment_date", "start_time"],
                condition=Q(status__in=ACTIVE_APPOINTMENT_STATUSES),
                name="uniq_active_doctor_appointment_slot",
            ),
            models.UniqueConstraint(
                fields=["patient", "appointment_date", "start_time"],
                condition=Q(status__in=ACTIVE_APPOINTMENT_STATUSES),
                name="uniq_active_patient_appointment_slot",
            ),
        ]
        indexes = [
            models.Index(fields=["institution_id", "appointment_date", "status"]),
            models.Index(fields=["patient", "appointment_date"]),
        ]

    def __str__(self) -> str:
        return f"{self.reference_code} ({self.get_status_display()})"
