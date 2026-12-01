from django.urls import path
from . import api_views

urlpatterns = [
    path("kpis/", api_views.SummaryKPIAPIView.as_view(), name="api_kpis"),
    path("appointments/", api_views.AppointmentTrendsAPIView.as_view(), name="api_appt_trends"),
    path("incidents/", api_views.IncidentTrendsAPIView.as_view(), name="api_incident_trends"),
    path("response-times/", api_views.ResponseTimeAPIView.as_view(), name="api_response_times"),
]
