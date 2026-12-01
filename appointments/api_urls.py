from django.urls import path

from . import api_views

urlpatterns = [
    path("", api_views.AppointmentListCreateAPIView.as_view(), name="api_appointments_list"),
    path("<uuid:pk>/", api_views.AppointmentDetailAPIView.as_view(), name="api_appointments_detail"),
    path("<uuid:pk>/cancel/", api_views.AppointmentCancelAPIView.as_view(), name="api_appointments_cancel"),
]
