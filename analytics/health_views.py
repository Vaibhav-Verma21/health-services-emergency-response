from django.http import JsonResponse
from django.views import View
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import UserRole
from accounts.permissions import HasRolePermission, RoleRequiredMixin
from .queries import (
    get_appointment_trends,
    get_incident_trends,
    get_response_time_distribution,
    get_summary_kpis,
)


class HealthCheckView(View):
    """Lightweight liveness probe."""
    def get(self, request):
        return JsonResponse({"status": "ok"})


class ReadinessCheckView(View):
    """Readiness probe: checks DB connectivity."""
    def get(self, request):
        try:
            from django.db import connection
            with connection.cursor() as cur:
                cur.execute("SELECT 1")
            return JsonResponse({"status": "ready", "db": "ok"})
        except Exception as exc:
            return JsonResponse({"status": "not_ready", "error": str(exc)}, status=503)
