from django.urls import path

from . import views

app_name = "staff"

urlpatterns = [
    path("doctors/", views.DoctorDirectoryView.as_view(), name="directory"),
    path("manage/", views.StaffRosterManageView.as_view(), name="manage"),
    path("my-schedule/", views.MyScheduleView.as_view(), name="my_schedule"),
]
