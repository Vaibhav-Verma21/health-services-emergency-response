import uuid
from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models


class UserRole(models.TextChoices):
    STUDENT_STAFF = "STUDENT_STAFF", "Student / Staff"
    MEDICAL_OFFICER = "MEDICAL_OFFICER", "Medical Officer"
    NURSING_STAFF = "NURSING_STAFF", "Nursing Staff"
    EMERGENCY_RESPONDER = "EMERGENCY_RESPONDER", "Emergency Responder"
    HEALTH_ADMIN = "HEALTH_ADMIN", "Health Centre Administrator"
    DEAN = "DEAN", "Dean of Student Welfare"
    SYSTEM_ADMIN = "SYSTEM_ADMIN", "System Administrator"


class User(AbstractUser):
    """Custom user model with UUID primary key, institution scope, and strict RBAC role."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    institution_id = models.CharField(
        max_length=64,
        default=getattr(settings, "DEFAULT_INSTITUTION_ID", "campus-main"),
        db_index=True,
    )
    role = models.CharField(
        max_length=32,
        choices=UserRole.choices,
        default=UserRole.STUDENT_STAFF,
        db_index=True,
    )
    phone = models.CharField(max_length=20, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        indexes = [
            models.Index(fields=["institution_id", "role"]),
        ]

    @property
    def is_clinical_staff(self) -> bool:
        return self.role in {UserRole.MEDICAL_OFFICER, UserRole.NURSING_STAFF}

    @property
    def is_health_admin(self) -> bool:
        return self.role == UserRole.HEALTH_ADMIN

    @property
    def is_system_admin(self) -> bool:
        return self.role == UserRole.SYSTEM_ADMIN

    @property
    def is_dean(self) -> bool:
        return self.role == UserRole.DEAN

    @property
    def is_responder(self) -> bool:
        return self.role == UserRole.EMERGENCY_RESPONDER

    @property
    def can_access_visit_records(self) -> bool:
        # Dean and System Admin are strictly forbidden from individual clinical records.
        return self.role in {UserRole.STUDENT_STAFF, UserRole.MEDICAL_OFFICER}

    def __str__(self) -> str:
        return f"{self.get_full_name() or self.username} ({self.get_role_display()})"


class UserProfile(models.Model):
    """Extended campus profile for students, staff, and clinicians."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    institution_id = models.CharField(
        max_length=64,
        default=getattr(settings, "DEFAULT_INSTITUTION_ID", "campus-main"),
        db_index=True,
    )
    user = models.OneToOneField(User, on_delete=models.CASCADE, related_name="profile")
    campus_id_number = models.CharField(max_length=40, blank=True, default="", db_index=True)
    department_or_hostel = models.CharField(max_length=120, blank=True, default="")
    emergency_contact_name = models.CharField(max_length=120, blank=True, default="")
    emergency_contact_phone = models.CharField(max_length=20, blank=True, default="")
    preferred_language = models.CharField(
        max_length=8,
        choices=[("en", "English"), ("hi", "Hindi"), ("pa", "Punjabi")],
        default="en",
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f"Profile<{self.user.username}>"
