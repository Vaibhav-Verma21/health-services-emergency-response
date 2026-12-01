from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import get_object_or_404
from rest_framework import serializers, status
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts.models import UserRole
from accounts.permissions import HasRolePermission
from .models import Appointment
from .services import book_appointment, cancel_appointment, reschedule_appointment, update_appointment_status


class AppointmentSerializer(serializers.ModelSerializer):
    doctor_name = serializers.CharField(source="doctor.user.get_full_name", read_only=True)
    patient_username = serializers.CharField(source="patient.username", read_only=True)

    class Meta:
        model = Appointment
        fields = [
            "id",
            "reference_code",
            "patient",
            "patient_username",
            "doctor",
            "doctor_name",
            "slot",
            "appointment_date",
            "start_time",
            "end_time",
            "status",
            "reason",
            "history",
            "created_at",
        ]
        read_only_fields = fields


class AppointmentListCreateAPIView(APIView):
    permission_classes = [HasRolePermission]
    allowed_roles = (
        UserRole.STUDENT_STAFF,
        UserRole.MEDICAL_OFFICER,
        UserRole.NURSING_STAFF,
        UserRole.HEALTH_ADMIN,
    )

    def get(self, request):
        qs = Appointment.objects.select_related("patient", "doctor__user")
        if request.user.role == UserRole.STUDENT_STAFF:
            qs = qs.filter(patient=request.user)
        elif request.user.role == UserRole.MEDICAL_OFFICER:
            qs = qs.filter(doctor__user=request.user)
        serializer = AppointmentSerializer(qs[:50], many=True)
        return Response({"results": serializer.data})

    def post(self, request):
        slot_id = request.data.get("slot_id")
        reason = request.data.get("reason", "")
        if not slot_id:
            return Response({"detail": "slot_id is required."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            appt = book_appointment(patient=request.user, slot_id=slot_id, reason=reason, actor=request.user)
            return Response(AppointmentSerializer(appt).data, status=status.HTTP_201_CREATED)
        except ValidationError as exc:
            return Response({"detail": exc.messages}, status=status.HTTP_400_BAD_REQUEST)


class AppointmentDetailAPIView(APIView):
    permission_classes = [HasRolePermission]
    allowed_roles = (
        UserRole.STUDENT_STAFF,
        UserRole.MEDICAL_OFFICER,
        UserRole.NURSING_STAFF,
        UserRole.HEALTH_ADMIN,
    )

    def patch(self, request, pk):
        appt = get_object_or_404(Appointment, id=pk)
        try:
            if "new_slot_id" in request.data:
                appt = reschedule_appointment(appointment=appt, new_slot_id=request.data["new_slot_id"], actor=request.user)
            elif "status" in request.data:
                appt = update_appointment_status(appointment=appt, new_status=request.data["status"], actor=request.user)
            return Response(AppointmentSerializer(appt).data)
        except PermissionDenied as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_403_FORBIDDEN)
        except ValidationError as exc:
            return Response({"detail": exc.messages}, status=status.HTTP_400_BAD_REQUEST)


class AppointmentCancelAPIView(APIView):
    permission_classes = [HasRolePermission]
    allowed_roles = (UserRole.STUDENT_STAFF, UserRole.NURSING_STAFF, UserRole.HEALTH_ADMIN)

    def post(self, request, pk):
        appt = get_object_or_404(Appointment, id=pk)
        try:
            appt = cancel_appointment(appointment=appt, actor=request.user, reason=request.data.get("reason", ""))
            return Response(AppointmentSerializer(appt).data)
        except PermissionDenied as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_403_FORBIDDEN)
        except ValidationError as exc:
            return Response({"detail": exc.messages}, status=status.HTTP_400_BAD_REQUEST)
