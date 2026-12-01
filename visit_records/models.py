import uuid
from django.conf import settings
from django.db import models

from appointments.models import Appointment
from staff.models import Staff

from .encryption import EncryptedTextField


class VisitRecord(models.Model):
    """
    Clinical visit record with field-level encryption on all health content.

    Access is strictly limited to:
    - The patient themselves (own records only)
    - The attending Medical Officer who created the record

    Dean and System Admin roles are FORBIDDEN from accessing this model.
    Every read and write is logged in audit.HealthRecordAccessLog.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    institution_id = models.CharField(
        max_length=64,
        default=getattr(settings, "DEFAULT_INSTITUTION_ID", "campus-main"),
        db_index=True,
    )
    patient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="visit_records",
    )
    appointment = models.OneToOneField(
        Appointment,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="visit_record",
    )
    attending_doctor = models.ForeignKey(
        Staff,
        on_delete=models.PROTECT,
        related_name="visit_records",
    )

    # All clinical fields are encrypted at the field level
    chief_complaint = EncryptedTextField()
    history_of_present_illness = EncryptedTextField(blank=True, default="")
    examination_findings = EncryptedTextField(blank=True, default="")
    diagnosis = EncryptedTextField()
    treatment_plan = EncryptedTextField(blank=True, default="")
    medications_prescribed = EncryptedTextField(blank=True, default="")
    follow_up_instructions = EncryptedTextField(blank=True, default="")
    doctor_notes = EncryptedTextField(blank=True, default="")

    is_confidential = models.BooleanField(default=False)
    visit_date = models.DateField(db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-visit_date"]
        indexes = [
            models.Index(fields=["patient", "visit_date"]),
            models.Index(fields=["attending_doctor", "visit_date"]),
        ]

    def __str__(self) -> str:
        return f"Visit {self.id} — {self.visit_date} (encrypted)"
