from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import UserRole
from accounts.permissions import HasRolePermission
from .queries import get_appointment_trends, get_incident_trends, get_response_time_distribution, get_summary_kpis


class SummaryKPIAPIView(APIView):
    permission_classes = [HasRolePermission]
    allowed_roles = (UserRole.HEALTH_ADMIN, UserRole.DEAN)

    def get(self, request):
        days = int(request.GET.get("days", 30))
        return Response(get_summary_kpis(institution_id=request.user.institution_id, days=days))


class AppointmentTrendsAPIView(APIView):
    permission_classes = [HasRolePermission]
    allowed_roles = (UserRole.HEALTH_ADMIN, UserRole.DEAN)

    def get(self, request):
        days = int(request.GET.get("days", 30))
        return Response(get_appointment_trends(institution_id=request.user.institution_id, days=days))


class IncidentTrendsAPIView(APIView):
    permission_classes = [HasRolePermission]
    allowed_roles = (UserRole.HEALTH_ADMIN, UserRole.DEAN)

    def get(self, request):
        days = int(request.GET.get("days", 30))
        return Response(get_incident_trends(institution_id=request.user.institution_id, days=days))


class ResponseTimeAPIView(APIView):
    permission_classes = [HasRolePermission]
    allowed_roles = (UserRole.HEALTH_ADMIN,)

    def get(self, request):
        days = int(request.GET.get("days", 30))
        return Response(get_response_time_distribution(institution_id=request.user.institution_id, days=days))
