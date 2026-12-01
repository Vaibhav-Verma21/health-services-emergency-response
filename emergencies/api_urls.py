from django.urls import path

from . import api_views

urlpatterns = [
    path("", api_views.IncidentListCreateAPIView.as_view(), name="api_incidents_list"),
    path("<uuid:pk>/acknowledge/", api_views.IncidentAcknowledgeAPIView.as_view(), name="api_incidents_ack"),
    path("<uuid:pk>/status/", api_views.IncidentStatusAPIView.as_view(), name="api_incidents_status"),
]
