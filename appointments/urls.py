from django.urls import path

from . import views

app_name = "appointments"

urlpatterns = [
    path("", views.AppointmentListView.as_view(), name="list"),
    path("book/", views.BookAppointmentView.as_view(), name="book"),
    path("<uuid:pk>/", views.AppointmentDetailView.as_view(), name="detail"),
]
