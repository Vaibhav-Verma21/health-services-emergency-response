from .services import unread_count


def unread_notifications(request):
    return {"unread_notification_count": unread_count(request.user)}
