from django.shortcuts import render
from django.views.generic import TemplateView

from accounts.models import UserRole
from accounts.permissions import RoleRequiredMixin

from .queries import (
    get_appointment_trends,
    get_incident_trends,
    get_response_time_distribution,
    get_summary_kpis,
)


class HealthAdminAnalyticsView(RoleRequiredMixin, TemplateView):
    allowed_roles = (UserRole.HEALTH_ADMIN,)
    template_name = "analytics/health_admin.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        institution_id = self.request.user.institution_id
        ctx["kpis"] = get_summary_kpis(institution_id=institution_id)
        ctx["appointment_trends"] = get_appointment_trends(institution_id=institution_id)
        ctx["incident_trends"] = get_incident_trends(institution_id=institution_id)
        ctx["response_distribution"] = get_response_time_distribution(institution_id=institution_id)
        return ctx


class DeanDashboardView(RoleRequiredMixin, TemplateView):
    """
    Dean of Student Welfare sees ONLY aggregate, de-identified statistics.
    Individual patient records, visit records, or incidents are strictly forbidden.
    """
    allowed_roles = (UserRole.DEAN,)
    template_name = "analytics/dean_dashboard.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        institution_id = self.request.user.institution_id
        ctx["kpis"] = get_summary_kpis(institution_id=institution_id)
        ctx["appointment_trends"] = get_appointment_trends(institution_id=institution_id)
        ctx["incident_trends"] = get_incident_trends(institution_id=institution_id)
        # Note: NO individual health records, NO patient details, NO personal info
        return ctx
