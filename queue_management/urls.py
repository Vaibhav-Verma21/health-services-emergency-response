from django.urls import path

from . import views

app_name = "queue_management"

urlpatterns = [
    path("", views.LiveQueueView.as_view(), name="live"),
    path("kiosk/", views.PublicKioskView.as_view(), name="kiosk"),
]
