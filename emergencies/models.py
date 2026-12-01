import uuid
from django.conf import settings
from django.db import models
from django.utils import timezone

from staff.models import Staff


class Location(models.Model):
    """Campus building or landmark for reliable manual location fallback and map display."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    institution_id = models.CharField(
        max_length=64,
        default=getattr(settings, "DEFAULT_INSTITUTION_ID", "campus-main"),
        db_index=True,
    )
    name = models.CharField(max_length=120)
    zone = models.CharField(max_length=80, blank=True, default="")
    latitude = models.FloatField(null=True, blank=True)
    longitude = models.FloatField(null=True, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        unique_together = [("institution_id", "name")]
        ordering = ["name"]

    def __str__(self) -> str:
        return f"{self.name} ({self.zone})" if self.zone else self.name


class EmergencyCategory(models.Model):
    class Priority(models.TextChoices):
        CRITICAL = "CRITICAL", "Critical"
        HIGH = "HIGH", "High"
        MEDIUM = "MEDIUM", "Medium"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    institution_id = models.CharField(
        max_length=64,
        default=getattr(settings, "DEFAULT_INSTITUTION_ID", "campus-main"),
        db_index=True,
    )
    name = models.CharField(max_length=100)
    code = models.CharField(max_length=32)
    default_priority = models.CharField(max_length=16, choices=Priority.choices, default=Priority.HIGH)
    is_active = models.BooleanField(default=True)

    class Meta:
        unique_together = [("institution_id", "code")]
        ordering = ["name"]

    def __str__(self) -> str:
        return self.name


class EscalationRule(models.Model):
    """Configurable acknowledgement SLA and escalation tier per category or global default."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    institution_id = models.CharField(
        max_length=64,
        default=getattr(settings, "DEFAULT_INSTITUTION_ID", "campus-main"),
        db_index=True,
    )
    category = models.ForeignKey(
        EmergencyCategory,
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="escalation_rules",
    )
    tier = models.PositiveIntegerField(default=1)
    ack_timeout_seconds = models.PositiveIntegerField(default=120)
    target_role = models.CharField(max_length=32, default="EMERGENCY_RESPONDER")
    notify_sms_fallback = models.BooleanField(default=True)

    class Meta:
        ordering = ["tier"]
        unique_together = [("institution_id", "category", "tier")]

    def __str__(self) -> str:
        cat_name = self.category.name if self.category else "Default"
        return f"{cat_name} - Tier {self.tier} ({self.ack_timeout_seconds}s -> {self.target_role})"


class IncidentStatus(models.TextChoices):
    RAISED = "RAISED", "Incident Raised"
    ASSIGNED = "ASSIGNED", "Assigned"
    ACKNOWLEDGED = "ACKNOWLEDGED", "Acknowledged"
    EN_ROUTE = "EN_ROUTE", "Responder En Route"
    ARRIVED = "ARRIVED", "Responder Arrived"
    RESOLVED = "RESOLVED", "Resolved"


class Incident(models.Model):
    """Emergency incident with durable escalate_at deadline in PostgreSQL."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    institution_id = models.CharField(
        max_length=64,
        default=getattr(settings, "DEFAULT_INSTITUTION_ID", "campus-main"),
        db_index=True,
    )
    reference_code = models.CharField(max_length=32, unique=True, db_index=True)
    idempotency_key = models.CharField(max_length=64, unique=True, null=True, blank=True)
    reporter = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reported_incidents",
    )
    contact_phone = models.CharField(max_length=20, blank=True, default="")
    category = models.ForeignKey(EmergencyCategory, on_delete=models.PROTECT, related_name="incidents")
    description = models.TextField(max_length=1000)
    location = models.ForeignKey(Location, on_delete=models.SET_NULL, null=True, blank=True, related_name="incidents")
    manual_location_note = models.CharField(max_length=200, blank=True, default="")
    latitude = models.FloatField(null=True, blank=True)
    longitude = models.FloatField(null=True, blank=True)
    attachment = models.FileField(upload_to="incidents/", null=True, blank=True)
    status = models.CharField(
        max_length=20,
        choices=IncidentStatus.choices,
        default=IncidentStatus.RAISED,
        db_index=True,
    )
    assigned_to = models.ForeignKey(
        Staff,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="assigned_incidents",
    )
    current_tier = models.PositiveIntegerField(default=1)
    escalate_at = models.DateTimeField(null=True, blank=True, db_index=True)
    sla_breached = models.BooleanField(default=False, db_index=True)

    raised_at = models.DateTimeField(default=timezone.now, db_index=True)
    assigned_at = models.DateTimeField(null=True, blank=True)
    acknowledged_at = models.DateTimeField(null=True, blank=True)
    en_route_at = models.DateTimeField(null=True, blank=True)
    arrived_at = models.DateTimeField(null=True, blank=True)
    resolved_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-raised_at"]
        indexes = [
            models.Index(fields=["institution_id", "status", "escalate_at"]),
            models.Index(fields=["institution_id", "raised_at"]),
        ]

    @property
    def time_to_assignment_seconds(self) -> float | None:
        if self.assigned_at and self.raised_at:
            return round((self.assigned_at - self.raised_at).total_seconds(), 2)
        return None

    @property
    def time_to_acknowledge_seconds(self) -> float | None:
        if self.acknowledged_at and self.raised_at:
            return round((self.acknowledged_at - self.raised_at).total_seconds(), 2)
        return None

    @property
    def time_to_arrival_seconds(self) -> float | None:
        if self.arrived_at and self.raised_at:
            return round((self.arrived_at - self.raised_at).total_seconds(), 2)
        return None

    @property
    def time_to_resolution_seconds(self) -> float | None:
        if self.resolved_at and self.raised_at:
            return round((self.resolved_at - self.raised_at).total_seconds(), 2)
        return None

    def __str__(self) -> str:
        return f"{self.reference_code} [{self.get_status_display()}]"


class IncidentAssignment(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    incident = models.ForeignKey(Incident, on_delete=models.CASCADE, related_name="assignments")
    responder = models.ForeignKey(Staff, on_delete=models.PROTECT, related_name="incident_assignments")
    assigned_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    tier = models.PositiveIntegerField(default=1)
    is_active = models.BooleanField(default=True)
    notes = models.CharField(max_length=255, blank=True, default="")
    assigned_at = models.DateTimeField(auto_now_add=True)


class IncidentTimeline(models.Model):
    """Immutable append-only response timeline for each incident."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    incident = models.ForeignKey(Incident, on_delete=models.CASCADE, related_name="timeline")
    previous_status = models.CharField(max_length=20, blank=True, default="")
    new_status = models.CharField(max_length=20)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
    )
    notes = models.CharField(max_length=255, blank=True, default="")
    created_at = models.DateTimeField(default=timezone.now, db_index=True)

    class Meta:
        ordering = ["created_at"]

    def save(self, *args, **kwargs):
        if not self._state.adding:
            raise ValueError("IncidentTimeline events are immutable and cannot be overwritten.")
        super().save(*args, **kwargs)
