from django.urls import path

from .views import AuditViewerView

app_name = "audit"

urlpatterns = [
    path("", AuditViewerView.as_view(), name="viewer"),
]
