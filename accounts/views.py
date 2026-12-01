from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin
from django.contrib.auth.views import LoginView, LogoutView
from django.shortcuts import get_object_or_404, redirect, render
from django.utils import timezone
from django.views import View
from django.views.generic import TemplateView

from .forms import AdminUserCreateForm, CampusAuthenticationForm, ProfileUpdateForm
from .models import User, UserProfile, UserRole
from .permissions import RoleRequiredMixin
from .services import create_user_with_profile, update_user_role


class HomeView(TemplateView):
    """Landing page with immediate 2-tap access to emergency reporting."""

    template_name = "accounts/home.html"

    def dispatch(self, request, *args, **kwargs):
        if request.user.is_authenticated:
            return redirect("dashboard")
        return super().dispatch(request, *args, **kwargs)


class AccessDeniedView(TemplateView):
    template_name = "accounts/access_denied.html"


class CampusLoginView(LoginView):
    template_name = "accounts/login.html"
    authentication_form = CampusAuthenticationForm
    redirect_authenticated_user = True


class CampusLogoutView(LogoutView):
    next_page = "accounts:login"


class DashboardRouterView(LoginRequiredMixin, View):
    """Route authenticated users to their role-specific workspace."""

    def get(self, request):
        role = request.user.role
        if role == UserRole.STUDENT_STAFF:
            return redirect("accounts:student_dashboard")
        if role == UserRole.MEDICAL_OFFICER:
            return redirect("accounts:medical_officer_dashboard")
        if role == UserRole.NURSING_STAFF:
            return redirect("accounts:nursing_dashboard")
        if role == UserRole.EMERGENCY_RESPONDER:
            return redirect("emergencies:responder_inbox")
        if role == UserRole.HEALTH_ADMIN:
            return redirect("accounts:health_admin_dashboard")
        if role == UserRole.DEAN:
            return redirect("analytics:dean_dashboard")
        if role == UserRole.SYSTEM_ADMIN:
            return redirect("accounts:system_admin_dashboard")
        return redirect("access_denied")


class StudentDashboardView(RoleRequiredMixin, TemplateView):
    allowed_roles = (UserRole.STUDENT_STAFF,)
    template_name = "accounts/dashboards/student.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        from appointments.models import Appointment
        from emergencies.models import Incident
        from queue_management.models import QueueToken

        today = timezone.localdate()
        ctx["upcoming_appointments"] = (
            Appointment.objects.filter(patient=self.request.user, appointment_date__gte=today)
            .select_related("doctor__user")
            .order_by("appointment_date", "start_time")[:5]
        )
        ctx["active_tokens"] = QueueToken.objects.filter(
            patient=self.request.user,
            token_date=today,
            status__in=["WAITING", "CALLED", "IN_CONSULTATION"],
        ).select_related("doctor__user")
        ctx["recent_incidents"] = Incident.objects.filter(reporter=self.request.user).order_by("-created_at")[:5]
        return ctx


class MedicalOfficerDashboardView(RoleRequiredMixin, TemplateView):
    allowed_roles = (UserRole.MEDICAL_OFFICER,)
    template_name = "accounts/dashboards/medical_officer.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        from appointments.models import Appointment
        from queue_management.models import QueueToken
        from staff.models import Staff

        today = timezone.localdate()
        staff_profile = Staff.objects.filter(user=self.request.user).first()
        ctx["staff_profile"] = staff_profile
        if staff_profile:
            ctx["today_appointments"] = (
                Appointment.objects.filter(doctor=staff_profile, appointment_date=today)
                .select_related("patient")
                .order_by("start_time")
            )
            ctx["assigned_queue"] = (
                QueueToken.objects.filter(
                    doctor=staff_profile,
                    token_date=today,
                    status__in=["WAITING", "CALLED", "IN_CONSULTATION"],
                )
                .select_related("patient")
                .order_by("token_number")
            )
        return ctx


class NursingDashboardView(RoleRequiredMixin, TemplateView):
    allowed_roles = (UserRole.NURSING_STAFF,)
    template_name = "accounts/dashboards/nursing.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        from queue_management.models import QueueToken

        today = timezone.localdate()
        ctx["today_tokens"] = (
            QueueToken.objects.filter(token_date=today)
            .select_related("patient", "doctor__user")
            .order_by("token_number")[:25]
        )
        return ctx


class HealthAdminDashboardView(RoleRequiredMixin, TemplateView):
    allowed_roles = (UserRole.HEALTH_ADMIN,)
    template_name = "accounts/dashboards/health_admin.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        from appointments.models import Appointment
        from emergencies.models import Incident
        from staff.models import Staff

        today = timezone.localdate()
        ctx["active_incidents"] = (
            Incident.objects.exclude(status="RESOLVED")
            .select_related("category", "location", "assigned_to__user")
            .order_by("-created_at")[:10]
        )
        ctx["today_appointment_count"] = Appointment.objects.filter(appointment_date=today).count()
        ctx["on_duty_staff_count"] = Staff.objects.filter(is_active=True, is_on_duty=True).count()
        return ctx


class SystemAdminDashboardView(RoleRequiredMixin, TemplateView):
    allowed_roles = (UserRole.SYSTEM_ADMIN,)
    template_name = "accounts/dashboards/system_admin.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        from audit.models import AuditLog

        ctx["user_count"] = User.objects.count()
        ctx["recent_audits"] = AuditLog.objects.select_related("actor")[:15]
        return ctx


class ProfileView(LoginRequiredMixin, View):
    template_name = "accounts/profile.html"

    def get(self, request):
        profile, _ = UserProfile.objects.get_or_create(
            user=request.user,
            defaults={"institution_id": request.user.institution_id},
        )
        form = ProfileUpdateForm(instance=profile, user=request.user)
        return render(request, self.template_name, {"form": form, "profile": profile})

    def post(self, request):
        profile, _ = UserProfile.objects.get_or_create(
            user=request.user,
            defaults={"institution_id": request.user.institution_id},
        )
        form = ProfileUpdateForm(request.POST, instance=profile, user=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, "Profile updated.")
            return redirect("accounts:profile")
        return render(request, self.template_name, {"form": form, "profile": profile})


class UserManagementView(RoleRequiredMixin, View):
    allowed_roles = (UserRole.HEALTH_ADMIN, UserRole.SYSTEM_ADMIN)
    template_name = "accounts/user_management.html"

    def get(self, request):
        users = User.objects.select_related("profile").order_by("role", "username")
        form = AdminUserCreateForm()
        return render(
            request,
            self.template_name,
            {"users": users, "form": form, "roles": UserRole.choices},
        )

    def post(self, request):
        action = request.POST.get("action", "create")
        if action == "update_role":
            target = get_object_or_404(User, id=request.POST.get("user_id"))
            new_role = request.POST.get("role")
            if new_role in dict(UserRole.choices):
                update_user_role(target_user=target, new_role=new_role, actor=request.user)
                messages.success(request, f"Updated role for {target.username}.")
            return redirect("accounts:user_management")

        form = AdminUserCreateForm(request.POST)
        if form.is_valid():
            cd = form.cleaned_data
            create_user_with_profile(
                username=cd["username"],
                email=cd.get("email", ""),
                password=cd["password"],
                first_name=cd["first_name"],
                last_name=cd.get("last_name", ""),
                role=cd["role"],
                phone=cd.get("phone", ""),
                campus_id_number=cd.get("campus_id_number", ""),
                department_or_hostel=cd.get("department_or_hostel", ""),
                institution_id=request.user.institution_id,
                actor=request.user,
            )
            messages.success(request, f"Created account for {cd['username']}.")
            return redirect("accounts:user_management")

        users = User.objects.select_related("profile").order_by("role", "username")
        return render(
            request,
            self.template_name,
            {"users": users, "form": form, "roles": UserRole.choices},
        )
