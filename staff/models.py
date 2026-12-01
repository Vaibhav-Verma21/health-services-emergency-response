import uuid
from django.conf import settings
from django.db import models
from django.db.models import F, Q


class StaffType(models.TextChoices):
    MEDICAL_OFFICER = "MEDICAL_OFFICER", "Medical Officer"
    NURSING_STAFF = "NURSING_STAFF", "Nursing Staff"
    EMERGENCY_RESPONDER = "EMERGENCY_RESPONDER", "Emergency Responder"


class Staff(models.Model):
    """Clinical and emergency staff profile linked to a User account."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    institution_id = models.CharField(
        max_length=64,
        default=getattr(settings, "DEFAULT_INSTITUTION_ID", "campus-main"),
        db_index=True,
    )
    user = models.OneToOneField(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="staff_profile")
    staff_type = models.CharField(max_length=32, choices=StaffType.choices, db_index=True)
    department = models.CharField(max_length=100, db_index=True)
    designation = models.CharField(max_length=100, blank=True, default="")
    qualification = models.CharField(max_length=160, blank=True, default="")
    consultation_room = models.CharField(max_length=40, blank=True, default="")
    is_on_duty = models.BooleanField(default=True, db_index=True)
    is_active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [
            models.Index(fields=["institution_id", "staff_type", "is_on_duty", "is_active"]),
        ]

    def __str__(self) -> str:
        return f"{self.user.get_full_name() or self.user.username} - {self.department}"


class Shift(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    institution_id = models.CharField(
        max_length=64,
        default=getattr(settings, "DEFAULT_INSTITUTION_ID", "campus-main"),
        db_index=True,
    )
    name = models.CharField(max_length=64)
    start_time = models.TimeField()
    end_time = models.TimeField()

    class Meta:
        unique_together = [("institution_id", "name")]

    def __str__(self) -> str:
        return f"{self.name} ({self.start_time:%H:%M}-{self.end_time:%H:%M})"


class Roster(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    institution_id = models.CharField(
        max_length=64,
        default=getattr(settings, "DEFAULT_INSTITUTION_ID", "campus-main"),
        db_index=True,
    )
    staff = models.ForeignKey(Staff, on_delete=models.CASCADE, related_name="rosters")
    shift = models.ForeignKey(Shift, on_delete=models.PROTECT, related_name="rosters")
    roster_date = models.DateField(db_index=True)
    is_published = models.BooleanField(default=True)
    notes = models.CharField(max_length=255, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["staff", "roster_date", "shift"], name="uniq_staff_roster_shift"),
        ]
        ordering = ["roster_date", "shift__start_time"]


class Leave(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    institution_id = models.CharField(
        max_length=64,
        default=getattr(settings, "DEFAULT_INSTITUTION_ID", "campus-main"),
        db_index=True,
    )
    staff = models.ForeignKey(Staff, on_delete=models.CASCADE, related_name="leaves")
    start_date = models.DateField()
    end_date = models.DateField()
    reason = models.CharField(max_length=255, blank=True, default="")
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.APPROVED)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(end_date__gte=F("start_date")), name="chk_leave_dates_valid"),
        ]


class AvailabilitySlot(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    institution_id = models.CharField(
        max_length=64,
        default=getattr(settings, "DEFAULT_INSTITUTION_ID", "campus-main"),
        db_index=True,
    )
    doctor = models.ForeignKey(Staff, on_delete=models.CASCADE, related_name="availability_slots")
    slot_date = models.DateField(db_index=True)
    start_time = models.TimeField()
    end_time = models.TimeField()
    is_booked = models.BooleanField(default=False, db_index=True)
    is_blocked = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["doctor", "slot_date", "start_time"], name="uniq_doctor_slot"),
            models.CheckConstraint(condition=Q(end_time__gt=F("start_time")), name="chk_slot_time_valid"),
        ]
        indexes = [
            models.Index(fields=["doctor", "slot_date", "is_booked", "is_blocked"]),
        ]
        ordering = ["slot_date", "start_time"]

    def __str__(self) -> str:
        return f"{self.doctor} | {self.slot_date} {self.start_time:%H:%M}-{self.end_time:%H:%M}"
