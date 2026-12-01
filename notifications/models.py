import uuid
from django.conf import settings
from django.db import models


class NotificationCategory(models.TextChoices):
    APPOINTMENT = "APPOINTMENT", "Appointment"
    QUEUE = "QUEUE", "OPD Queue"
    EMERGENCY = "EMERGENCY", "Emergency"
    SYSTEM = "SYSTEM", "System"


class Notification(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    institution_id = models.CharField(
        max_length=64,
        default=getattr(settings, "DEFAULT_INSTITUTION_ID", "campus-main"),
        db_index=True,
    )
    recipient = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="notifications",
    )
    category = models.CharField(
        max_length=20,
        choices=NotificationCategory.choices,
        default=NotificationCategory.SYSTEM,
        db_index=True,
    )
    title = models.CharField(max_length=160)
    message = models.TextField(max_length=2000)
    is_read = models.BooleanField(default=False, db_index=True)
    delivered_sms = models.BooleanField(default=False)
    delivered_push = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["recipient", "is_read", "created_at"]),
        ]

    def __str__(self) -> str:
        return f"[{self.category}] {self.title} → {self.recipient.username}"
