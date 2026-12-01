import logging
from django.conf import settings
from .models import Notification, NotificationCategory

logger = logging.getLogger(__name__)


def send_user_notification(*, user, title: str, message: str, category: str = NotificationCategory.SYSTEM) -> Notification:
    """Create an in-app notification and optionally dispatch push/SMS."""
    notif = Notification.objects.create(
        institution_id=getattr(user, "institution_id", settings.DEFAULT_INSTITUTION_ID),
        recipient=user,
        category=category,
        title=title[:160],
        message=message[:2000],
    )
    _try_push(notif, user)
    return notif


def send_emergency_alert(*, user, incident, message: str) -> Notification:
    """High-priority emergency alert: in-app + push + SMS fallback."""
    notif = Notification.objects.create(
        institution_id=getattr(user, "institution_id", settings.DEFAULT_INSTITUTION_ID),
        recipient=user,
        category=NotificationCategory.EMERGENCY,
        title=f"EMERGENCY: {incident.reference_code}",
        message=message[:2000],
    )
    _try_push(notif, user)
    _try_sms(notif, user, message)
    return notif


def _try_push(notif: Notification, user) -> None:
    if not getattr(settings, "WEB_PUSH_ENABLED", False):
        return
    try:
        from pywebpush import webpush, WebPushException
        import json

        sub = getattr(user, "push_subscription", None)
        if not sub:
            return
        webpush(
            subscription_info={"endpoint": sub.endpoint, "keys": {"p256dh": sub.p256dh, "auth": sub.auth}},
            data=json.dumps({"title": notif.title, "body": notif.message}),
            vapid_private_key=settings.VAPID_PRIVATE_KEY,
            vapid_claims={"sub": settings.VAPID_ADMIN_EMAIL},
        )
        notif.delivered_push = True
        notif.save(update_fields=["delivered_push"])
    except Exception as exc:
        logger.warning("Web push failed for user %s: %s", user.id, exc)


def _try_sms(notif: Notification, user, message: str) -> None:
    provider = getattr(settings, "SMS_PROVIDER", "mock")
    phone = getattr(user, "phone", "")
    if not phone or not phone.strip():
        return
    try:
        if provider == "mock":
            logger.info("[SMS MOCK] To=%s: %s", phone, message[:160])
            notif.delivered_sms = True
            notif.save(update_fields=["delivered_sms"])
        elif provider == "webhook":
            import requests

            requests.post(
                settings.SMS_WEBHOOK_URL,
                json={"to": phone, "message": message[:160], "sender": settings.SMS_SENDER_ID},
                timeout=5,
            )
            notif.delivered_sms = True
            notif.save(update_fields=["delivered_sms"])
    except Exception as exc:
        logger.warning("SMS dispatch failed for user %s: %s", user.id, exc)


def mark_all_read(*, user) -> int:
    return Notification.objects.filter(recipient=user, is_read=False).update(is_read=True)


def unread_count(user) -> int:
    if not user or not user.is_authenticated:
        return 0
    return Notification.objects.filter(recipient=user, is_read=False).count()
