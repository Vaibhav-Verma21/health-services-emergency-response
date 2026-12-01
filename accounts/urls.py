from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

app_name = "accounts"

urlpatterns = [
    path("login/", views.CampusLoginView.as_view(), name="login"),
    path("logout/", views.CampusLogoutView.as_view(), name="logout"),
    path("profile/", views.ProfileView.as_view(), name="profile"),
    path("users/", views.UserManagementView.as_view(), name="user_management"),
    # Password reset
    path(
        "password-reset/",
        auth_views.PasswordResetView.as_view(template_name="accounts/password_reset.html"),
        name="password_reset",
    ),
    path(
        "password-reset/done/",
        auth_views.PasswordResetDoneView.as_view(template_name="accounts/password_reset_done.html"),
        name="password_reset_done",
    ),
    # Role dashboards
    path("dashboard/student/", views.StudentDashboardView.as_view(), name="student_dashboard"),
    path("dashboard/medical-officer/", views.MedicalOfficerDashboardView.as_view(), name="medical_officer_dashboard"),
    path("dashboard/nursing/", views.NursingDashboardView.as_view(), name="nursing_dashboard"),
    path("dashboard/health-admin/", views.HealthAdminDashboardView.as_view(), name="health_admin_dashboard"),
    path("dashboard/system-admin/", views.SystemAdminDashboardView.as_view(), name="system_admin_dashboard"),
]
