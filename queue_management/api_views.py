from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import User, UserRole
from accounts.permissions import HasRolePermission
from staff.models import Staff
from .models import QueueToken
from .services import get_kiosk_snapshot, get_patient_queue_position, issue_token, transition_token


class QueueTokenSerializer(serializers.ModelSerializer):
    doctor_name = serializers.CharField(source="doctor.user.get_full_name", read_only=True)

    class Meta:
        model = QueueToken
        fields = [
            "id",
            "token_date",
            "token_number",
            "token_code",
            "doctor",
            "doctor_name",
            "status",
            "called_at",
            "started_at",
            "completed_at",
        ]


class QueueListAPIView(APIView):
    permission_classes = [HasRolePermission]
    allowed_roles = (
        UserRole.STUDENT_STAFF,
        UserRole.MEDICAL_OFFICER,
        UserRole.NURSING_STAFF,
        UserRole.HEALTH_ADMIN,
    )

    def get(self, request):
        today = timezone.localdate()
        qs = QueueToken.objects.filter(token_date=today).select_related("doctor__user").order_by("token_number")
        if request.user.role == UserRole.STUDENT_STAFF:
            qs = qs.filter(patient=request.user)
        return Response({"results": QueueTokenSerializer(qs, many=True).data})


class QueueStatusPublicAPIView(APIView):
    """De-identified live queue status for kiosk and polling clients."""

    permission_classes = [AllowAny]

    def get(self, request):
        return Response({"tokens": get_kiosk_snapshot(), "updated_at": timezone.now().isoformat()})


class QueueTokenIssueAPIView(APIView):
    permission_classes = [HasRolePermission]
    allowed_roles = (UserRole.STUDENT_STAFF, UserRole.NURSING_STAFF, UserRole.HEALTH_ADMIN)

    def post(self, request):
        patient_id = request.data.get("patient_id")
        patient = get_object_or_404(User, id=patient_id) if patient_id and request.user.role != UserRole.STUDENT_STAFF else request.user
        doctor_id = request.data.get("doctor_id")
        doctor = Staff.objects.filter(id=doctor_id).first() if doctor_id else None
        try:
            token = issue_token(
                patient=patient,
                doctor=doctor,
                actor=request.user,
                institution_id=request.user.institution_id,
            )
            data = QueueTokenSerializer(token).data
            data["queue_position"] = get_patient_queue_position(token)
            return Response(data, status=status.HTTP_201_CREATED)
        except (ValidationError, PermissionDenied) as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

    def patch(self, request):
        token = get_object_or_404(QueueToken, id=request.data.get("token_id"))
        try:
            updated = transition_token(token=token, new_status=request.data.get("status"), actor=request.user)
            return Response(QueueTokenSerializer(updated).data)
        except (ValidationError, PermissionDenied) as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_403_FORBIDDEN)
