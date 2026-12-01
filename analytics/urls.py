from django.urls import path
from . import views

app_name = "analytics"

urlpatterns = [
    path("", views.HealthAdminAnalyticsView.as_view(), name="health_admin"),
    path("dean/", views.DeanDashboardView.as_view(), name="dean_dashboard"),
]
