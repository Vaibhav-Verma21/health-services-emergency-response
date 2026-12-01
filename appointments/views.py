from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views import View

from accounts.models import UserRole
from accounts.permissions import RoleRequiredMixin
from staff.models import AvailabilitySlot, Staff
from .models import Appointment, AppointmentStatus
from .services import book_appointment, cancel_appointment, reschedule_appointment, update_appointment_status


class AppointmentListView(RoleRequiredMixin, View):
    allowed_roles = (
        UserRole.STUDENT_STAFF,
        UserRole.MEDICAL_OFFICER,
        UserRole.NURSING_STAFF,
        UserRole.HEALTH_ADMIN,
    )
    template_name = "appointments/list.html"

    def get(self, request):
        qs = Appointment.objects.select_related("patient", "doctor__user")
        if request.user.role == UserRole.STUDENT_STAFF:
            qs = qs.filter(patient=request.user)
        elif request.user.role == UserRole.MEDICAL_OFFICER:
            staff_obj = Staff.objects.filter(user=request.user).first()
            qs = qs.filter(doctor=staff_obj) if staff_obj else qs.none()
        return render(
            request,
            self.template_name,
            {"appointments": qs[:50], "statuses": AppointmentStatus.choices},
        )


class BookAppointmentView(RoleRequiredMixin, View):
    allowed_roles = (UserRole.STUDENT_STAFF, UserRole.HEALTH_ADMIN, UserRole.NURSING_STAFF)
    template_name = "appointments/book.html"

    def get(self, request):
        today = timezone.localdate()
        slots = (
            AvailabilitySlot.objects.filter(slot_date__gte=today, is_booked=False, is_blocked=False)
            .select_related("doctor__user")
            .order_by("slot_date", "start_time")
        )
        selected_slot_id = request.GET.get("slot_id", "")
        return render(request, self.template_name, {"slots": slots, "selected_slot_id": selected_slot_id})

    def post(self, request):
        slot_id = request.POST.get("slot_id")
        reason = request.POST.get("reason", "")
        try:
            appt = book_appointment(patient=request.user, slot_id=slot_id, reason=reason, actor=request.user)
            messages.success(request, f"Booked appointment {appt.reference_code}.")
            return redirect("appointments:detail", pk=appt.id)
        except ValidationError as exc:
            messages.error(request, "; ".join(exc.messages))
            return redirect("appointments:book")


class AppointmentDetailView(RoleRequiredMixin, View):
    allowed_roles = (
        UserRole.STUDENT_STAFF,
        UserRole.MEDICAL_OFFICER,
        UserRole.NURSING_STAFF,
        UserRole.HEALTH_ADMIN,
    )
    template_name = "appointments/detail.html"

    def get(self, request, pk):
        appt = get_object_or_404(Appointment.objects.select_related("patient", "doctor__user"), id=pk)
        if request.user.role == UserRole.STUDENT_STAFF and appt.patient_id != request.user.id:
            raise PermissionDenied("Access denied.")
        open_slots = AvailabilitySlot.objects.filter(
            slot_date__gte=timezone.localdate(),
            is_booked=False,
            is_blocked=False,
        ).select_related("doctor__user")[:20]
        return render(
            request,
            self.template_name,
            {"appointment": appt, "open_slots": open_slots, "statuses": AppointmentStatus.choices},
        )

    def post(self, request, pk):
        appt = get_object_or_404(Appointment, id=pk)
        action = request.POST.get("action")
        try:
            if action == "cancel":
                cancel_appointment(appointment=appt, actor=request.user, reason=request.POST.get("reason", ""))
                messages.success(request, "Appointment cancelled.")
            elif action == "reschedule":
                reschedule_appointment(appointment=appt, new_slot_id=request.POST.get("new_slot_id"), actor=request.user)
                messages.success(request, "Appointment rescheduled.")
            elif action == "update_status":
                update_appointment_status(appointment=appt, new_status=request.POST.get("status"), actor=request.user)
                messages.success(request, "Appointment status updated.")
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, str(exc))
        return redirect("appointments:detail", pk=appt.id)
