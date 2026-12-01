from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import get_object_or_404
from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import UserRole
from accounts.permissions import HasRolePermission
from .models import EmergencyCategory, Incident, Location
from .services import acknowledge_incident, raise_incident, update_incident_status


class IncidentSerializer(serializers.ModelSerializer):
    category_name = serializers.CharField(source="category.name", read_only=True)
    location_name = serializers.CharField(source="location.name", read_only=True, default="")

    class Meta:
        model = Incident
        fields = [
            "id",
            "reference_code",
            "category",
            "category_name",
            "description",
            "location",
            "location_name",
            "manual_location_note",
            "latitude",
            "longitude",
            "status",
            "current_tier",
            "escalate_at",
            "sla_breached",
            "raised_at",
            "assigned_at",
            "acknowledged_at",
            "arrived_at",
            "resolved_at",
            "time_to_acknowledge_seconds",
            "time_to_arrival_seconds",
            "time_to_resolution_seconds",
        ]


class IncidentListCreateAPIView(APIView):
    permission_classes = [HasRolePermission]
    allowed_roles = (
        UserRole.STUDENT_STAFF,
        UserRole.EMERGENCY_RESPONDER,
        UserRole.HEALTH_ADMIN,
        UserRole.MEDICAL_OFFICER,
        UserRole.NURSING_STAFF,
    )

    def get(self, request):
        qs = Incident.objects.select_related("category", "location").order_by("-raised_at")
        if request.user.role == UserRole.STUDENT_STAFF:
            qs = qs.filter(reporter=request.user)
        return Response({"results": IncidentSerializer(qs[:50], many=True).data})

    def post(self, request):
        category = get_object_or_404(EmergencyCategory, id=request.data.get("category_id"))
        location_id = request.data.get("location_id")
        location = Location.objects.filter(id=location_id).first() if location_id else None
        try:
            incident = raise_incident(
                reporter=request.user,
                category=category,
                description=request.data.get("description", ""),
                contact_phone=request.data.get("contact_phone", ""),
                location=location,
                manual_location_note=request.data.get("manual_location_note", ""),
                latitude=request.data.get("latitude"),
                longitude=request.data.get("longitude"),
                idempotency_key=request.data.get("idempotency_key"),
                institution_id=request.user.institution_id,
            )
            return Response(IncidentSerializer(incident).data, status=status.HTTP_201_CREATED)
        except ValidationError as exc:
            return Response({"detail": exc.messages}, status=status.HTTP_400_BAD_REQUEST)


class IncidentAcknowledgeAPIView(APIView):
    permission_classes = [HasRolePermission]
    allowed_roles = (UserRole.EMERGENCY_RESPONDER, UserRole.HEALTH_ADMIN)

    def post(self, request, pk):
        incident = get_object_or_404(Incident, id=pk)
        try:
            updated = acknowledge_incident(incident=incident, actor=request.user, notes=request.data.get("notes", ""))
            return Response(IncidentSerializer(updated).data)
        except (ValidationError, PermissionDenied) as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)


class IncidentStatusAPIView(APIView):
    permission_classes = [HasRolePermission]
    allowed_roles = (UserRole.EMERGENCY_RESPONDER, UserRole.HEALTH_ADMIN)

    def post(self, request, pk):
        incident = get_object_or_404(Incident, id=pk)
        try:
            updated = update_incident_status(
                incident=incident,
                new_status=request.data.get("status"),
                actor=request.user,
                notes=request.data.get("notes", ""),
            )
            return Response(IncidentSerializer(updated).data)
        except (ValidationError, PermissionDenied) as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
