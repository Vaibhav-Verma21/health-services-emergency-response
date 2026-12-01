from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404, redirect, render
from django.views import View

from accounts.models import User, UserRole
from accounts.permissions import RoleRequiredMixin
from appointments.models import Appointment
from staff.models import Staff

from .forms import VisitRecordCreateForm
from .models import VisitRecord
from .services import create_visit_record, get_patient_records, get_visit_record


def _get_client_ip(request) -> str:
    forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
    return forwarded.split(",")[0].strip() if forwarded else request.META.get("REMOTE_ADDR", "")


class VisitRecordListView(RoleRequiredMixin, View):
    allowed_roles = (UserRole.STUDENT_STAFF, UserRole.MEDICAL_OFFICER)
    template_name = "visit_records/list.html"

    def get(self, request):
        if request.user.role == UserRole.STUDENT_STAFF:
            records = get_patient_records(actor=request.user, patient=request.user, ip_address=_get_client_ip(request))
            return render(request, self.template_name, {"records": records, "is_own": True})
        # Medical Officer: search by patient
        patient_id = request.GET.get("patient_id")
        if patient_id:
            patient = get_object_or_404(User, id=patient_id)
            records = get_patient_records(actor=request.user, patient=patient, ip_address=_get_client_ip(request))
        else:
            records = []
            patient = None
        patients = User.objects.filter(role=UserRole.STUDENT_STAFF).order_by("username")[:100]
        return render(request, self.template_name, {"records": records, "patients": patients, "selected_patient": patient})


class VisitRecordDetailView(LoginRequiredMixin, View):
    template_name = "visit_records/detail.html"

    def get(self, request, pk):
        try:
            record = get_visit_record(actor=request.user, record_id=pk, ip_address=_get_client_ip(request))
        except PermissionDenied as exc:
            messages.error(request, str(exc))
            return redirect("access_denied")
        return render(request, self.template_name, {"record": record})


class CreateVisitRecordView(RoleRequiredMixin, View):
    allowed_roles = (UserRole.MEDICAL_OFFICER,)
    template_name = "visit_records/create.html"

    def get(self, request):
        appointment_id = request.GET.get("appointment_id")
        appointment = Appointment.objects.filter(id=appointment_id).select_related("patient").first() if appointment_id else None
        patients = User.objects.filter(role=UserRole.STUDENT_STAFF).order_by("username")[:100]
        return render(request, self.template_name, {
            "form": VisitRecordCreateForm(),
            "appointment": appointment,
            "patients": patients,
        })

    def post(self, request):
        form = VisitRecordCreateForm(request.POST)
        if form.is_valid():
            patient_id = request.POST.get("patient_id")
            patient = get_object_or_404(User, id=patient_id)
            appointment_id = request.POST.get("appointment_id")
            appointment = Appointment.objects.filter(id=appointment_id).first() if appointment_id else None
            try:
                record = create_visit_record(
                    actor=request.user,
                    patient=patient,
                    appointment=appointment,
                    form_data=form.cleaned_data,
                    institution_id=request.user.institution_id,
                    ip_address=_get_client_ip(request),
                )
                messages.success(request, f"Visit record created for {patient.get_full_name() or patient.username}.")
                return redirect("visit_records:detail", pk=record.id)
            except PermissionDenied as exc:
                messages.error(request, str(exc))
        patients = User.objects.filter(role=UserRole.STUDENT_STAFF).order_by("username")[:100]
        return render(request, self.template_name, {"form": form, "patients": patients})
