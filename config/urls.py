from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from accounts.views import AccessDeniedView, DashboardRouterView, HomeView
from analytics.health_views import HealthCheckView, ReadinessCheckView

urlpatterns = [
    path("health/", HealthCheckView.as_view(), name="health_check"),
    path("ready/", ReadinessCheckView.as_view(), name="readiness_check"),
    path("i18n/", include("django.conf.urls.i18n")),
    path("admin/", admin.site.urls),
    path("", HomeView.as_view(), name="home"),
    path("dashboard/", DashboardRouterView.as_view(), name="dashboard"),
    path("access-denied/", AccessDeniedView.as_view(), name="access_denied"),
    # Web UI apps
    path("accounts/", include("accounts.urls")),
    path("staff/", include("staff.urls")),
    path("appointments/", include("appointments.urls")),
    path("queue/", include("queue_management.urls")),
    path("emergencies/", include("emergencies.urls")),
    path("notifications/", include("notifications.urls")),
    path("records/", include("visit_records.urls")),
    path("analytics/", include("analytics.urls")),
    path("audit/", include("audit.urls")),
    # REST API v1
    path("api/v1/appointments/", include("appointments.api_urls")),
    path("api/v1/queue/", include("queue_management.api_urls")),
    path("api/v1/incidents/", include("emergencies.api_urls")),
    path("api/v1/analytics/", include("analytics.api_urls")),
    # OpenAPI Schema & Docs
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/docs/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
]
