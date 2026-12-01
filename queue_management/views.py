from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views import View
from django.views.generic import TemplateView

from accounts.models import User, UserRole
from accounts.permissions import RoleRequiredMixin
from staff.models import Staff, StaffType
from .models import QueueToken, TokenStatus
from .services import get_kiosk_snapshot, get_patient_queue_position, issue_token, transition_token


class LiveQueueView(RoleRequiredMixin, View):
    allowed_roles = (
        UserRole.STUDENT_STAFF,
        UserRole.MEDICAL_OFFICER,
        UserRole.NURSING_STAFF,
        UserRole.HEALTH_ADMIN,
    )
    template_name = "queue_management/live.html"

    def get(self, request):
        today = timezone.localdate()
        tokens = (
            QueueToken.objects.filter(token_date=today)
            .select_related("patient", "doctor__user")
            .order_by("token_number")
        )
        my_tokens = list(tokens.filter(patient=request.user)) if request.user.role == UserRole.STUDENT_STAFF else []
        for t in my_tokens:
            t.queue_position = get_patient_queue_position(t)
        doctors = Staff.objects.filter(staff_type=StaffType.MEDICAL_OFFICER, is_active=True).select_related("user")
        patients = User.objects.filter(role=UserRole.STUDENT_STAFF, is_active=True).order_by("username")[:100]
        return render(
            request,
            self.template_name,
            {
                "tokens": tokens,
                "my_tokens": my_tokens,
                "doctors": doctors,
                "patients": patients,
                "statuses": TokenStatus.choices,
            },
        )

    def post(self, request):
        action = request.POST.get("action")
        try:
            if action == "issue":
                patient_id = request.POST.get("patient_id") or str(request.user.id)
                patient = get_object_or_404(User, id=patient_id)
                doctor_id = request.POST.get("doctor_id")
                doctor = Staff.objects.filter(id=doctor_id).first() if doctor_id else None
                token = issue_token(
                    patient=patient,
                    doctor=doctor,
                    actor=request.user,
                    institution_id=request.user.institution_id,
                )
                messages.success(request, f"Issued token {token.token_code}.")
            elif action == "transition":
                token = get_object_or_404(QueueToken, id=request.POST.get("token_id"))
                transition_token(token=token, new_status=request.POST.get("status"), actor=request.user)
                messages.success(request, f"Updated token {token.token_code}.")
        except (ValidationError, PermissionDenied) as exc:
            messages.error(request, str(exc))
        return redirect("queue_management:live")


class PublicKioskView(TemplateView):
    """Dedicated full-screen auto-updating public kiosk display with ZERO PII."""

    template_name = "queue_management/kiosk.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["kiosk_tokens"] = get_kiosk_snapshot()
        return ctx
