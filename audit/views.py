from django.views.generic import TemplateView

from accounts.models import UserRole
from accounts.permissions import RoleRequiredMixin
from .models import AuditLog, HealthRecordAccessLog


class AuditViewerView(RoleRequiredMixin, TemplateView):
    allowed_roles = (UserRole.HEALTH_ADMIN, UserRole.SYSTEM_ADMIN)
    template_name = "audit/viewer.html"

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        ctx["audit_logs"] = AuditLog.objects.select_related("actor")[:100]
        ctx["health_access_logs"] = HealthRecordAccessLog.objects.select_related("actor")[:100]
        return ctx
