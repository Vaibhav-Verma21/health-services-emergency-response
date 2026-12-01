from django.urls import path

from . import views

app_name = "emergencies"

urlpatterns = [
    path("raise/", views.RaiseEmergencyView.as_view(), name="raise"),
    path("inbox/", views.ResponderInboxView.as_view(), name="responder_inbox"),
    path("config/", views.EmergencyConfigView.as_view(), name="config"),
    path("<uuid:pk>/", views.IncidentDetailView.as_view(), name="detail"),
]
