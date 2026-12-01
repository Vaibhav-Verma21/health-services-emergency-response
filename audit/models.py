import uuid
from django.conf import settings
from django.db import models


class AuditLog(models.Model):
    """Immutable audit log for privileged and administrative actions (no PII/health content)."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    institution_id = models.CharField(
        max_length=64,
        default=getattr(settings, "DEFAULT_INSTITUTION_ID", "campus-main"),
        db_index=True,
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="audit_logs",
    )
    actor_role = models.CharField(max_length=32, blank=True, default="")
    action = models.CharField(max_length=64, db_index=True)
    target_type = models.CharField(max_length=64, db_index=True)
    target_id = models.CharField(max_length=64, blank=True, default="")
    metadata = models.JSONField(default=dict, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["institution_id", "action", "created_at"]),
        ]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValueError("AuditLog entries are immutable and cannot be modified.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("AuditLog entries are immutable and cannot be deleted.")


class HealthRecordAccessLog(models.Model):
    """Separate immutable audit log for every health-record read, create, update, or deletion."""

    class AccessType(models.TextChoices):
        READ = "READ", "Read"
        CREATE = "CREATE", "Create"
        UPDATE = "UPDATE", "Update"
        DELETE = "DELETE", "Delete"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    institution_id = models.CharField(
        max_length=64,
        default=getattr(settings, "DEFAULT_INSTITUTION_ID", "campus-main"),
        db_index=True,
    )
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="health_record_access_logs",
    )
    actor_role = models.CharField(max_length=32, blank=True, default="")
    visit_record_id = models.UUIDField(db_index=True)
    patient_id = models.UUIDField(db_index=True)
    access_type = models.CharField(max_length=16, choices=AccessType.choices, db_index=True)
    reason = models.CharField(max_length=160, blank=True, default="")
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["institution_id", "visit_record_id", "created_at"]),
        ]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValueError("HealthRecordAccessLog entries are immutable and cannot be modified.")
        super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise ValueError("HealthRecordAccessLog entries are immutable and cannot be deleted.")
